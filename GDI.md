# Watching GDI objects in Windows

[Watch-Gdi.ps1](Watch-Gdi.ps1) is a standalone companion to the PaperPort write-up. It samples one local process. It works independently of PaperPort and contains no data from the original troubleshooting.

1. Let the program finish starting. In Task Manager, open **Details** and find its PID.
2. In PowerShell on that computer, run the script from its folder. Replace `1234` with the PID.

   ```powershell
   .\Watch-Gdi.ps1 -ProcessId 1234 -Samples 30 -IntervalSeconds 2
   ```

3. Let a few samples pass, then repeat one action, such as opening and closing Image View with a test document. Pause and see where the count settles. Press **Ctrl+C** to stop early.

`ElapsedMs` is time since sampling began. `GdiObjects` is the current [Windows GDI object count](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getguiresources). `Change` is the difference from the first sample. A temporary jump can settle back down. If the resting count climbs with each cycle, repeat the test after changing one setting and compare the two runs. The count alone cannot identify the cause.

The script reads the counter and checks whether the original process has exited. It prints only the three numeric fields. It does not read documents, capture screenshots, save files or send results anywhere. Tested locally with PowerShell 7 on Windows.
