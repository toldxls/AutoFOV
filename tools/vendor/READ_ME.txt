Other people's code kept here so the build never depends on an install.

rcssmin.py           rcssmin 1.2.2 by André Malo, unchanged, from its source
                     release on PyPI (pypi.org/project/rcssmin). Apache License
                     2.0: rcssmin.LICENSE.txt. tools/embed_html.py uses it to
                     take comments and spare white space out of the dashboard's
                     CSS when rcssmin is not installed for the Python in use.

Why it is here: rcssmin is a small C extension with a plain-Python twin. It
has no ready-made build for a new Python, and on Homebrew's Python 3.15
(1/2/27) "pip3 install -r tools/requirements.txt" failed on it without anyone
noticing, so the CSS went into the firmware un-minified, about 7 KB bigger
after compression. The copy here is the plain-Python twin: slower, and the
same output.
