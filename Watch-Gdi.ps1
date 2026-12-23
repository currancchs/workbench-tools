#requires -Version 5.1
<#
.SYNOPSIS
    Sample the current GDI object count of one local Windows process.
.EXAMPLE
    .\Watch-Gdi.ps1 -ProcessId 1234 -Samples 30 -IntervalSeconds 2
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateRange(1, 2147483647)]
    [int] $ProcessId,

    [ValidateRange(1, 86400)]
    [int] $Samples = 30,

    [ValidateRange(1, 3600)]
    [int] $IntervalSeconds = 2
)

if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    throw 'This counter requires Windows.'
}

if (-not ('Workbench.GdiCounter' -as [type])) {
    Add-Type -ErrorAction Stop -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace Workbench {
    public static class GdiCounter {
        const uint QueryLimitedInformation = 0x1000;
        const uint Synchronize = 0x100000;
        const uint GdiObjects = 0;
        const uint WaitTimeout = 258;

        [DllImport("kernel32.dll", SetLastError = true)]
        static extern SafeProcessHandle OpenProcess(uint access, bool inherit, int id);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern uint WaitForSingleObject(SafeProcessHandle handle, uint timeout);
        [DllImport("kernel32.dll")]
        static extern void SetLastError(uint error);
        [DllImport("user32.dll", SetLastError = true)]
        static extern uint GetGuiResources(SafeProcessHandle handle, uint flags);

        public static SafeProcessHandle Open(int id) {
            return OpenProcess(QueryLimitedInformation | Synchronize, false, id);
        }

        public static uint? Sample(SafeProcessHandle handle) {
            // Distinguish a valid zero from a failed call on Windows PowerShell.
            SetLastError(0);
            uint count = GetGuiResources(handle, GdiObjects);
            int error = Marshal.GetLastWin32Error();
            uint state = WaitForSingleObject(handle, 0);
            if (state == 0) return null; // The original process exited.
            if (state != WaitTimeout) throw new Win32Exception();
            if (count == 0 && error != 0) throw new Win32Exception(error);
            return count;
        }
    }
}
'@
}

# Hold one read-only handle so a reused PID cannot switch the target.
$handle = [Workbench.GdiCounter]::Open($ProcessId)
try {
    if ($handle.IsInvalid) {
        Write-Warning 'Cannot open this process. Check the PID and your access.'
        return
    }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    for ($index = 1; $index -le $Samples; $index++) {
        if ($index -gt 1) { Start-Sleep -Seconds $IntervalSeconds }
        try {
            $count = [Workbench.GdiCounter]::Sample($handle)
        } catch {
            Write-Warning 'Could not read the GDI counter. Check that the process is in this Windows session.'
            break
        }
        if ($null -eq $count) { break }
        if ($index -eq 1) { $baseline = [long] $count }
        [pscustomobject]@{
            ElapsedMs = $clock.ElapsedMilliseconds
            GdiObjects = $count
            Change = [long] $count - $baseline
        }
    }
} finally {
    $handle.Dispose()
}
