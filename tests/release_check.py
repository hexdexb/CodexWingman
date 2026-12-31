from pathlib import Path
import subprocess,sys
root=Path(__file__).resolve().parent
exe=str(root.parent/'dist/CodexWingman.exe')
for args in [('verify.py',exe),('ui_check.py',),('exe_ui.py',exe)]:
    print('Checking',args[0],flush=True)
    subprocess.run([sys.executable,'-B','-X','utf8',str(root/args[0]),*args[1:]],timeout=165,check=True)
print('All release checks passed.')
