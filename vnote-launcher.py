#!/usr/bin/env python3
"""入口：让 vnote.py 从插件自带 site-packages 导入依赖。"""
import os, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__))
SITES = [os.path.join(HERE, "vnote-venv", "Lib", "site-packages")]
SITES += glob.glob(os.path.join(HERE, "vnote-venv", "lib", "python*", "site-packages"))
for SITE in SITES:
    if os.path.isdir(SITE): sys.path.insert(0, SITE)
import vnote
vnote.main()