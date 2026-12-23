"""Run in the staged app without accessing personal data."""
import ctypes
import http.client
import plistlib
import sys
import termios

assert sys.argv[1] == "validate"
assert sys.version_info >= (3, 9)
