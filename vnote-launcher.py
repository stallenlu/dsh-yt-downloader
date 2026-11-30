#!/usr/bin/env python3
"""入口：让 vnote.py 从插件自带 site-packages 导入依赖。"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "vnote-venv", "Lib", "site-packages")
if os.path.isdir(SITE): sys.path.insert(0, SITE)
import vnote
vnote.main()