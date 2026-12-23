"""One place for the app's name and version."""
import sys
from pathlib import Path
NAME='Golf Sim Vision'
VERSION='1.0.0'
def asset(name):
    """A bundled file, both from source and inside the packaged app."""
    return Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'assets'/name
