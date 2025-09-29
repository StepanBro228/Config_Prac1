@echo off
pushd %~dp0
python main.py --vfs ".\vfs\test2.xml" --log ".\logs\run.jsonl"
popd
pause

