"""pytest 配置文件"""
import sys
import os

# 将项目根目录加入 sys.path，确保 app 模块可导入
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
