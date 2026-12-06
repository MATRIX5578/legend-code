## Fix
- **pygame now installs on any Python:** the newest Python versions have no ready build of pygame, so the install failed ("Failed to build wheel"). Legend Code now tries pygame-ce, and if your Python is still too new it uses its own built-in Python 3.12 for your games automatically.

Already installed? It updates itself.
