#!/bin/bash
# 羽绒行业信息定时采集脚本

SCRIPT_DIR="/Users/huang/Documents/MyProject/DownInfoAssistant/DownInfoCollector"
LOG_DIR="$SCRIPT_DIR/logs"
mkdir -p "$LOG_DIR"

cd "$SCRIPT_DIR"
/usr/bin/python3 scripts/multi_source_collect.py >> "$LOG_DIR/collector.log" 2>&1
