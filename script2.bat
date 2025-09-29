@echo off
pushd %~dp0
python main.py --vfs ".\vfs\test.xml" --log ".\logs\run.jsonl"
popd
pause

