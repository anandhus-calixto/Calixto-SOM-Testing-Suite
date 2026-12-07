"""Single source of the app version, shown in the window title, splash
screen and test-page header.

Format MAJOR.MINOR.PATCH. On every change to the app:
  - bug fix only            -> raise PATCH          (1.1.0 -> 1.1.1)
  - new feature or board    -> raise MINOR, PATCH=0 (1.1.1 -> 1.2.0)
  - breaks old boards/setup -> raise MAJOR, rest=0  (1.4.2 -> 2.0.0)
Then add an entry at the top of CHANGELOG.md. CHANGELOG.md explains this
in full, with examples.
"""
APP_VERSION = "1.1.0"
