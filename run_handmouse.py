# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Start-up script used to build the Windows .exe (PyInstaller needs a plain script)."""

import sys

from handmouse.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
