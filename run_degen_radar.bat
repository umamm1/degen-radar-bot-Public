@echo off
cd /d C:\Users\ASUS\OneDrive\Documents\degen_radar

echo [%%date%% %%time%%] ==== START RUN ==== >> degen_radar_log.txt

call .venv\Scripts\activate.bat >> degen_radar_log.txt 2>&1
python degen_radar.py >> degen_radar_log.txt 2>&1

echo [%%date%% %%time%%] ==== END RUN (exit %%errorlevel%%) ==== >> degen_radar_log.txt
