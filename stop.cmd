@echo off
cd /d "%~dp0"
if not exist data mkdir data
type nul > data\stop.flag
echo Stop requested. The monitor exits after its current check.
