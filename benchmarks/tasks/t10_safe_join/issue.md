Security: download endpoint can read files outside the upload directory
A pen test showed that `safe_join` can be tricked into returning paths outside the base directory, e.g. into a sibling directory whose name starts with the same text. Please make it robust against traversal in general, not only the reported case.
