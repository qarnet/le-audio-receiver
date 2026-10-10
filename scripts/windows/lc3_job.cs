// SPDX-License-Identifier: MIT
// Standard-user process-tree ownership for the external Windows reference tool.
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Win32.SafeHandles;

public static class Lc3Job
{
    public sealed class Result
    {
        public int ExitCode;
        public string Stdout;
        public string Stderr;
        public bool TimedOut;
        public bool UnexpectedDescendants;
        public uint RemainingOwnedProcesses;
    }

    [StructLayout(LayoutKind.Sequential)] struct Security
    { public int Length; public IntPtr Descriptor; [MarshalAs(UnmanagedType.Bool)] public bool Inherit; }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct Startup
    {
        public int Size; public string Reserved, Desktop, Title;
        public uint X, Y, XSize, YSize, XCount, YCount, Fill, Flags;
        public ushort Show, ReservedSize; public IntPtr ReservedBytes, Stdin, Stdout, Stderr;
    }
    [StructLayout(LayoutKind.Sequential)] struct ProcessInfo
    { public IntPtr Process, Thread; public uint ProcessId, ThreadId; }
    [StructLayout(LayoutKind.Sequential)] struct BasicLimit
    {
        public long ProcessTime, JobTime; public uint Flags;
        public UIntPtr MinWorkingSet, MaxWorkingSet; public uint ActiveLimit;
        public UIntPtr Affinity; public uint Priority, Scheduling;
    }
    [StructLayout(LayoutKind.Sequential)] struct IoCounters
    { public ulong ReadCount, WriteCount, OtherCount, ReadBytes, WriteBytes, OtherBytes; }
    [StructLayout(LayoutKind.Sequential)] struct ExtendedLimit
    {
        public BasicLimit Basic; public IoCounters Io;
        public UIntPtr ProcessMemory, JobMemory, PeakProcessMemory, PeakJobMemory;
    }
    [StructLayout(LayoutKind.Sequential)] struct Accounting
    {
        public long UserTime, KernelTime, PeriodUserTime, PeriodKernelTime;
        public uint PageFaults, TotalProcesses, ActiveProcesses, TerminatedProcesses;
    }
    [DllImport("kernel32.dll", SetLastError = true)] static extern IntPtr CreateJobObject(IntPtr security, string name);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool SetInformationJobObject(IntPtr job, int kind, ref ExtendedLimit info, uint length);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool QueryInformationJobObject(IntPtr job, int kind, out Accounting info, uint length, IntPtr returned);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool TerminateJobObject(IntPtr job, uint exitCode);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool CreatePipe(out IntPtr read, out IntPtr write, ref Security security, uint size);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool SetHandleInformation(IntPtr handle, uint mask, uint flags);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr CreateFile(string name, uint access, uint share, ref Security security, uint creation, uint flags, IntPtr template);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool CreateProcess(string application, StringBuilder command, IntPtr processSecurity, IntPtr threadSecurity, bool inherit, uint flags, IntPtr environment, string directory, ref Startup startup, out ProcessInfo process);
    [DllImport("kernel32.dll", SetLastError = true)] static extern uint ResumeThread(IntPtr thread);
    [DllImport("kernel32.dll", SetLastError = true)] static extern uint WaitForSingleObject(IntPtr handle, uint milliseconds);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool GetExitCodeProcess(IntPtr process, out uint exitCode);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool TerminateProcess(IntPtr process, uint exitCode);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);

    static void Check(bool success) { if (!success) throw new Win32Exception(Marshal.GetLastWin32Error()); }
    static void Close(ref IntPtr handle) { if (handle != IntPtr.Zero && handle != new IntPtr(-1)) CloseHandle(handle); handle = IntPtr.Zero; }
    static uint Active(IntPtr job)
    {
        Accounting info;
        Check(QueryInformationJobObject(job, 1, out info, (uint)Marshal.SizeOf(typeof(Accounting)), IntPtr.Zero));
        return info.ActiveProcesses;
    }

    public static Result Run(string executable, string arguments, string directory, int timeoutMs)
    {
        if (timeoutMs < 1 || timeoutMs > 30000) throw new ArgumentOutOfRangeException("timeoutMs");
        IntPtr job = IntPtr.Zero, outRead = IntPtr.Zero, outWrite = IntPtr.Zero;
        IntPtr errRead = IntPtr.Zero, errWrite = IntPtr.Zero, input = IntPtr.Zero;
        ProcessInfo process = new ProcessInfo();
        StreamReader stdout = null, stderr = null;
        try
        {
            job = CreateJobObject(IntPtr.Zero, null); Check(job != IntPtr.Zero);
            ExtendedLimit limit = new ExtendedLimit(); limit.Basic.Flags = 0x2000; // KILL_ON_JOB_CLOSE
            Check(SetInformationJobObject(job, 9, ref limit, (uint)Marshal.SizeOf(typeof(ExtendedLimit))));
            Security security = new Security(); security.Length = Marshal.SizeOf(typeof(Security)); security.Inherit = true;
            Check(CreatePipe(out outRead, out outWrite, ref security, 0));
            Check(CreatePipe(out errRead, out errWrite, ref security, 0));
            Check(SetHandleInformation(outRead, 1, 0)); Check(SetHandleInformation(errRead, 1, 0));
            input = CreateFile("NUL", 0x80000000, 3, ref security, 3, 0, IntPtr.Zero);
            Check(input != new IntPtr(-1));
            Startup startup = new Startup(); startup.Size = Marshal.SizeOf(typeof(Startup));
            startup.Flags = 0x100; startup.Stdin = input; startup.Stdout = outWrite; startup.Stderr = errWrite;
            Check(CreateProcess(executable, new StringBuilder("\"" + executable + "\" " + arguments), IntPtr.Zero,
                IntPtr.Zero, true, 0x08000004, IntPtr.Zero, directory, ref startup, out process)); // suspended, no window
            // Assign while suspended: no child can escape during an assignment race.
            Check(AssignProcessToJobObject(job, process.Process));
            stdout = new StreamReader(new FileStream(new SafeFileHandle(outRead, true), FileAccess.Read)); outRead = IntPtr.Zero;
            stderr = new StreamReader(new FileStream(new SafeFileHandle(errRead, true), FileAccess.Read)); errRead = IntPtr.Zero;
            Task<string> outTask = Task.Run(delegate { return stdout.ReadToEnd(); });
            Task<string> errTask = Task.Run(delegate { return stderr.ReadToEnd(); });
            Close(ref outWrite); Close(ref errWrite); Close(ref input);
            Check(ResumeThread(process.Thread) != 0xffffffff);
            uint wait = WaitForSingleObject(process.Process, (uint)timeoutMs);
            if (wait != 0 && wait != 258) throw new Win32Exception(Marshal.GetLastWin32Error());
            bool timedOut = wait == 258;
            uint code = 1;
            if (!timedOut) Check(GetExitCodeProcess(process.Process, out code));
            if (!timedOut)
            {
                Close(ref process.Thread); Close(ref process.Process);
                // Job accounting can briefly lag process-handle signaling.
                Stopwatch settle = Stopwatch.StartNew();
                while (Active(job) != 0 && settle.ElapsedMilliseconds < 250) Thread.Sleep(10);
            }
            bool descendants = !timedOut && Active(job) != 0;
            // Always stop remaining descendants before waiting for redirected EOF.
            Check(TerminateJobObject(job, 1));
            Stopwatch cleanup = Stopwatch.StartNew();
            while (Active(job) != 0 && cleanup.ElapsedMilliseconds < 5000) Thread.Sleep(20);
            uint remaining = Active(job);
            if (remaining != 0) throw new TimeoutException("Owned process tree did not stop");
            if (!Task.WaitAll(new Task[] { outTask, errTask }, 5000)) throw new TimeoutException("Redirected output did not drain");
            return new Result { ExitCode = timedOut || descendants ? 1 : unchecked((int)code), Stdout = outTask.Result,
                Stderr = errTask.Result, TimedOut = timedOut, UnexpectedDescendants = descendants, RemainingOwnedProcesses = remaining };
        }
        finally
        {
            if (job != IntPtr.Zero) TerminateJobObject(job, 1);
            // Also covers failure before job assignment; root is still suspended.
            if (process.Process != IntPtr.Zero) TerminateProcess(process.Process, 1);
            Close(ref process.Thread); Close(ref process.Process); Close(ref job);
            Close(ref outRead); Close(ref outWrite); Close(ref errRead); Close(ref errWrite); Close(ref input);
            if (stdout != null) stdout.Dispose(); if (stderr != null) stderr.Dispose();
        }
    }
}
