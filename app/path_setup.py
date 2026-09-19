"""
Настройка путей для ARES пакета.
"""

import sys
from pathlib import Path

# Добавляем корневую директорию в sys.path
root = Path(__file__).parent.parent
if str(root) not in sys.path:
    sys.path.insert(0, str(root))
