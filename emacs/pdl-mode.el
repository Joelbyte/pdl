;;; pdl-mode.el --- Edit and run pdl (PLATO Datalog) programs  -*- lexical-binding: t; -*-

;;; Commentary:

;; A major mode for pdl program files, derived from prolog-mode (indentation, syntax), and an
;; inferior REPL running pdl's interactive toplevel (`pdl -i'), used the way prolog-mode uses
;; SWI-Prolog:
;;
;;   C-c C-b   load the buffer (saved first) as the program: files loaded before are
;;             unloaded (load_program/1); starts the REPL if it is not running
;;   C-c C-f   consult a file, adding to the program  (also C-c C-l)
;;   C-c C-r   consult the region
;;   C-c C-p   consult the predicate at point (its clauses in this buffer)
;;   C-c C-c b / f / r / p   the same ("compile", as in prolog-mode)
;;   C-c C-z   switch to the REPL (and back, from the REPL); C-c C-m as well
;;   C-c C-q   type a query in the minibuffer and run it in the REPL
;;   C-c C-e   run the query written on this line after "?-" (e.g. in a comment:
;;             % ?- path(a, X).), consulting the buffer first if needed; then move to the
;;             next such line, so C-c C-e repeatedly steps through a file's examples
;;   C-c C-k   make: reload the files that changed
;;   C-c C-o   listing of the predicate at point
;;
;; In the REPL (*pdl*), type goals after ?- as in SWI-Prolog: consult/1, listing/1, make/0,
;; assert/1, findall/3, aggregate_all/3, time/1, ... (help. lists them), or any query.
;;
;; Setup, in init.el:
;;
;;   (add-to-list 'load-path "/path/to/pdl/emacs")
;;   (require 'pdl-mode)                          ; .lp files open in pdl-mode
;;   (setq pdl-program-args '("-i" "--device" "cpu"))   ; options of the toplevel
;;
;; The REPL runs the command `pdl-program' ("pdl", found on `exec-path').  If pdl is
;; installed in a virtual environment that is not on the path, give its command:
;;
;;   (setq pdl-program "/path/to/venv/bin/pdl")
;;
;; or run the module with that environment's Python:
;;
;;   (setq pdl-program "/path/to/venv/bin/python"
;;         pdl-program-args '("-m" "pdl" "-i"))

;;; Code:

(require 'comint)
(require 'ansi-color)
(require 'prolog)

(defgroup pdl nil
  "PLATO Datalog: editing programs and running pdl's toplevel."
  :group 'languages
  :prefix "pdl-")

(defcustom pdl-program "pdl"
  "The pdl command: a name found on `exec-path', or a file name.
To use pdl from a virtual environment, give its bin/pdl, or its
bin/python with `pdl-program-args' (\"-m\" \"pdl\" \"-i\")."
  :type 'string)

(defcustom pdl-program-args '("-i")
  "Arguments of `pdl-program' for the interactive toplevel (keep -i)."
  :type '(repeat string))

(defcustom pdl-repl-colors t
  "Show the toplevel in pdl's colours (logo, answers, errors) in the REPL.
The toplevel is asked for them with PDL_COLOR (24-bit colour from
Emacs 28 on, 256 colours before).  nil: plain text, highlighted by
`pdl-repl-font-lock-keywords'."
  :type 'boolean)

(defcustom pdl-repl-buffer-name "*pdl*"
  "Name of the REPL buffer."
  :type 'string)

(defconst pdl-prompt-regexp "^\\(?:\\?- \\||    \\||: \\)"
  "The toplevel's prompts: a query, a continuation line, a [user] clause.")

(defvar pdl--source-buffer nil
  "The last pdl-mode buffer that talked to the REPL (C-c C-z returns there).")

(defvar-local pdl--buffer-copy nil
  "The temporary file a buffer without a file is loaded from.")

(defvar-local pdl--consulted-tick nil
  "The buffer's modification tick when it was last consulted.
See `pdl-query-at-point'.")

;;;; The REPL

(defvar pdl-repl-font-lock-keywords
  '(("^\\(?:ERROR\\|Warning\\):.*" . font-lock-warning-face)
    ("^\\(?:\\?- \\)?\\(%.*\\)" 1 font-lock-comment-face)
    ("\\_<\\([A-Z][A-Za-z0-9_]*\\) = " 1 font-lock-variable-name-face)
    ("\\_<\\(true\\|false\\)\\.$" 1 font-lock-constant-face))
  "Highlighting in the REPL buffer.")

(defvar pdl-repl-mode-map
  (let ((map (make-sparse-keymap)))
    (set-keymap-parent map comint-mode-map)
    (define-key map (kbd "C-c C-z") #'pdl-switch-to-source)
    map)
  "Keymap of `pdl-repl-mode'.")

(define-derived-mode pdl-repl-mode comint-mode "pdl"
  "Major mode of the pdl REPL: pdl's interactive toplevel under comint.
\\{pdl-repl-mode-map}"
  (setq-local comint-prompt-regexp pdl-prompt-regexp)
  (setq-local comint-prompt-read-only t)
  (setq-local comint-input-ignoredups t)
  (setq-local comint-process-echoes nil)
  (if pdl-repl-colors   ; (the toplevel's own colours, or font-lock's)
      (progn (setq-local font-lock-defaults '(nil t))
             (setq-local ansi-color-for-comint-mode t)
             (add-hook 'comint-output-filter-functions #'ansi-color-process-output nil t))
    (setq-local font-lock-defaults '(pdl-repl-font-lock-keywords t)))
  (setq-local paragraph-start pdl-prompt-regexp)
  ;; ERROR: /path/file.lp:12: ... jumps to the line (RET or mouse on it, or C-x `)
  (setq-local compilation-error-regexp-alist
              '(("^\\(?:ERROR\\|Warning\\): \\(/[^:\n]+\\):\\([0-9]+\\):" 1 2)))
  (compilation-shell-minor-mode 1))

(defun pdl-process ()
  "The running REPL process, or nil."
  (let ((proc (get-buffer-process pdl-repl-buffer-name)))
    (and proc (process-live-p proc) proc)))

(defun pdl--at-prompt-p (proc)
  "Does the output of PROC end with a prompt (the REPL waits for input)?"
  (with-current-buffer (process-buffer proc)
    (save-excursion
      (goto-char (process-mark proc))
      (forward-line 0)
      (looking-at pdl-prompt-regexp))))

(defun pdl-start ()
  "Start the REPL if it is not running; return its process."
  (or (pdl-process)
      (let ((buf (get-buffer-create pdl-repl-buffer-name)))
        (with-current-buffer buf
          (let ((default-directory (or (and pdl--source-buffer (buffer-live-p pdl--source-buffer)
                                            (buffer-local-value 'default-directory pdl--source-buffer))
                                       default-directory)))
            (let ((process-connection-type nil)   ; (a pipe: no terminal echo)
                  (process-environment
                   (if pdl-repl-colors   ; (colours, no animations; COLUMNS: room for the logo)
                       (append (list (if (>= emacs-major-version 28) "PDL_COLOR=truecolor" "PDL_COLOR=256")
                                     (format "COLUMNS=%d" (max 40 (1- (window-width)))))
                               process-environment)
                     process-environment)))
              (apply #'make-comint-in-buffer "pdl" buf pdl-program nil pdl-program-args)))
          (pdl-repl-mode))
        (let ((proc (get-buffer-process buf))
              (deadline (+ (float-time) 60)))   ; (loading torch takes a few seconds)
          (while (and (process-live-p proc) (< (float-time) deadline)
                      (not (pdl--at-prompt-p proc)))
            (accept-process-output proc 0.1))
          proc))))

;;;###autoload
(defun run-pdl ()
  "Run pdl's interactive toplevel in a REPL buffer (or switch to it)."
  (interactive)
  (when (derived-mode-p 'pdl-mode)
    (setq pdl--source-buffer (current-buffer)))
  (pdl-start)
  (pop-to-buffer pdl-repl-buffer-name))

(defun pdl-switch-to-repl ()
  "Switch to the REPL, starting it if needed."
  (interactive)
  (run-pdl))

(defun pdl-switch-to-source ()
  "Switch back to the last pdl buffer that used the REPL."
  (interactive)
  (if (and pdl--source-buffer (buffer-live-p pdl--source-buffer))
      (pop-to-buffer pdl--source-buffer)
    (message "No pdl buffer to return to")))

(defun pdl-send-goal (goal)
  "Run GOAL in the REPL, as if typed there (the full stop is added if missing)."
  (when (derived-mode-p 'pdl-mode)
    (setq pdl--source-buffer (current-buffer)))
  (let* ((proc (pdl-start))
         (goal (string-trim goal))
         (goal (if (string-suffix-p "." goal) goal (concat goal "."))))
    (with-current-buffer (process-buffer proc)
      (goto-char (process-mark proc))
      (delete-region (point) (point-max))   ; (drop a half-typed input line)
      (insert goal)
      (comint-send-input))
    (display-buffer (process-buffer proc))))

(defun pdl--quote (file)
  "FILE as a quoted Prolog atom."
  (concat "'" (replace-regexp-in-string "'" "\\\\'" (expand-file-name file)) "'"))

;;;; Consulting

(defun pdl-consult-file (file)
  "Consult FILE in the REPL."
  (interactive (list (read-file-name "Consult file: " nil buffer-file-name t)))
  (pdl-send-goal (format "consult(%s)" (pdl--quote file))))

(defun pdl-consult-buffer ()
  "Load the current buffer as the program in the REPL, starting the REPL if needed.
Files loaded before are unloaded (load_program/1); asserted clauses stay.
The buffer is saved first; one without a file is loaded as a temporary copy."
  (interactive)
  (if buffer-file-name
      (when (buffer-modified-p) (save-buffer))
    (let ((file (expand-file-name (format "pdl-buffer-%s.lp" (emacs-pid)) temporary-file-directory)))
      (with-temp-file file (insert (buffer-string)))
      (setq-local pdl--buffer-copy file)))
  (pdl-send-goal (format "load_program(%s)" (pdl--quote (or buffer-file-name pdl--buffer-copy))))
  (setq pdl--consulted-tick (buffer-modified-tick)))

(defun pdl--consult-text (text what)
  "Consult TEXT, written to a temporary file named after WHAT."
  (let ((file (expand-file-name (format "pdl-%s-%s.lp" what (emacs-pid)) temporary-file-directory)))
    (with-temp-file file (insert text))
    (pdl-consult-file file)))

(defun pdl-consult-region (beg end)
  "Consult the region (its clauses, as a file of their own) in the REPL."
  (interactive "r")
  (pdl--consult-text (buffer-substring-no-properties beg end) "region"))

(defun pdl--predicate-at-point ()
  "Name of the predicate whose clause is at point."
  (save-excursion
    (prolog-beginning-of-clause)
    (skip-chars-forward " \t\n")
    (and (looking-at "[a-z][A-Za-z0-9_]*") (match-string-no-properties 0))))

(defun pdl-consult-predicate ()
  "Consult the predicate at point in the REPL.
In a buffer with a file, the buffer is saved and consulted again: a pdl
predicate defined in two sources holds the clauses of both (Prolog replaces it)."
  (interactive)
  (if buffer-file-name
      (pdl-consult-buffer)
    (pdl--consult-predicate-text)))

(defun pdl--consult-predicate-text ()
  "Consult the clauses of the predicate at point (those that start a line)."
  (let ((name (or (pdl--predicate-at-point) (user-error "No predicate at point")))
        (text (buffer-string))
        (clauses nil))
    (with-temp-buffer
      (insert text)
      (prolog-mode)
      (goto-char (point-min))
      (while (re-search-forward (concat "^" (regexp-quote name) "\\_>") nil t)
        (let ((b (match-beginning 0)))
          (prolog-end-of-clause)
          (push (buffer-substring-no-properties b (point)) clauses))))
    (pdl--consult-text (mapconcat #'identity (nreverse clauses) "\n") name)))

(defun pdl-query (goal)
  "Read a query GOAL in the minibuffer and run it in the REPL."
  (interactive "spdl ?- ")
  (pdl-send-goal goal))

(defconst pdl--example-regexp "\\?-[ \t]*\\(.*?\\)[ \t]*$"
  "A query written after ?- on a line (the rest of the line).")

(defun pdl-query-at-point ()
  "Run the query after \"?-\" on this line (or the next line with one) in the REPL.
The buffer is consulted first if it changed since (or was not consulted
yet); afterwards point moves to the next line with a query."
  (interactive)
  (forward-line 0)
  (unless (re-search-forward pdl--example-regexp nil t)
    (user-error "No ?- query below point"))
  (let ((goal (match-string-no-properties 1)))
    (unless (and (pdl-process) (eql pdl--consulted-tick (buffer-modified-tick)))
      (pdl-consult-buffer))
    (pdl-send-goal goal)
    (forward-line 1)
    (if (re-search-forward pdl--example-regexp nil t)
        (forward-line 0)
      (goto-char (point-max)))))

(defun pdl-make ()
  "Reload the consulted files that changed."
  (interactive)
  (pdl-send-goal "make"))

(defun pdl-listing ()
  "List the clauses of the predicate at point in the REPL."
  (interactive)
  (pdl-send-goal (format "listing(%s)" (or (pdl--predicate-at-point) (user-error "No predicate at point")))))

;;;; The program mode

(defvar pdl-mode-map
  (let ((map (make-sparse-keymap))
        (compile (make-sparse-keymap)))
    (set-keymap-parent map prolog-mode-map)
    (define-key map (kbd "C-c C-b") #'pdl-consult-buffer)
    (define-key map (kbd "C-c C-f") #'pdl-consult-file)
    (define-key map (kbd "C-c C-l") #'pdl-consult-file)
    (define-key map (kbd "C-c C-r") #'pdl-consult-region)
    (define-key map (kbd "C-c C-p") #'pdl-consult-predicate)
    (define-key map (kbd "C-c C-z") #'pdl-switch-to-repl)
    (define-key map (kbd "C-c C-m") #'pdl-switch-to-repl)
    (define-key map (kbd "C-c C-q") #'pdl-query)
    (define-key map (kbd "C-c C-e") #'pdl-query-at-point)
    (define-key map (kbd "C-c C-k") #'pdl-make)
    (define-key map (kbd "C-c C-o") #'pdl-listing)
    (define-key compile "b" #'pdl-consult-buffer)
    (define-key compile "f" #'pdl-consult-file)
    (define-key compile "r" #'pdl-consult-region)
    (define-key compile "p" #'pdl-consult-predicate)
    (define-key map (kbd "C-c C-c") compile)
    map)
  "Keymap of `pdl-mode'.")

(defvar pdl-font-lock-extra
  '(("^#\\(?:show\\|const\\|include\\|domain\\)\\_>" . font-lock-preprocessor-face)
    ("\\_<\\(min\\|max\\|sum\\|card\\)(" 1 font-lock-builtin-face)
    ("\\_<\\(notin\\|in\\|subset\\|div\\|mod\\)\\_>" 1 font-lock-keyword-face))
  "pdl's additions to prolog-mode's highlighting.")

(easy-menu-define pdl-mode-menu pdl-mode-map "Menu of pdl-mode."
  '("pdl"
    ["Load buffer as the program" pdl-consult-buffer t]
    ["Consult file..." pdl-consult-file t]
    ["Consult region" pdl-consult-region (use-region-p)]
    ["Consult predicate" pdl-consult-predicate t]
    ["Make" pdl-make t]
    ["Query..." pdl-query t]
    ["Run the ?- query on this line" pdl-query-at-point t]
    ["Listing of predicate" pdl-listing t]
    "---"
    ["Run / switch to REPL" pdl-switch-to-repl t]))

;;;###autoload
(define-derived-mode pdl-mode prolog-mode "pdl"
  "Major mode for pdl (PLATO Datalog) programs; prolog-mode's editing, pdl's REPL.
\\{pdl-mode-map}"
  (font-lock-add-keywords nil pdl-font-lock-extra))

;;;###autoload
(add-to-list 'auto-mode-alist '("\\.lp\\'" . pdl-mode))

(provide 'pdl-mode)
;;; pdl-mode.el ends here
