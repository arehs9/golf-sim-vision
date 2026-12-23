// Per-user installer. It needs no administrator rights and no other tools.
// Options for unattended use: /quiet  /dir=FOLDER  /links=FOLDER (shortcuts there, no Windows registration)
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

static class Setup {
    const string App = "Golf Sim Vision", Version = "@VERSION@";
    const string Key = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\GolfSimVision";
    static readonly string[] Files = { App + ".exe", "README.txt", "THIRD-PARTY-NOTICES.md", "LICENSE.txt", "Uninstall.exe" };
    static string dir, links; static bool quiet, uninstall;
    static string Exe { get { return Path.Combine(dir, App + ".exe"); } }
    static string Option(string[] args, string name) {
        var a = args.FirstOrDefault(x => x.StartsWith(name, StringComparison.OrdinalIgnoreCase));
        return a == null ? null : Path.GetFullPath(a.Substring(name.Length).Trim('"'));
    }
    [STAThread] static int Main(string[] args) {
        quiet = args.Contains("/quiet"); uninstall = args.Contains("/uninstall");
        links = Option(args, "/links=");
        dir = Option(args, "/dir=") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", App);
        Application.EnableVisualStyles();
        try { return uninstall ? Remove() : Install(); }
        catch (Exception e) { Say(e.Message, MessageBoxIcon.Error); return 1; }
    }
    static void Say(string words, MessageBoxIcon icon) {
        if (quiet) Console.Error.WriteLine(words); else MessageBox.Show(words, App, MessageBoxButtons.OK, icon);
    }
    static bool Ours(string folder) { return File.Exists(Path.Combine(folder, App + ".exe")) && Directory.Exists(Path.Combine(folder, "_internal")); }
    static void CheckClosed() {
        if (!File.Exists(Exe)) return;
        try { using (File.Open(Exe, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) { } }
        catch (IOException) { throw new Exception("Golf Sim Vision is open. Close it first. If you see no window, right-click its icon near the clock and choose Exit."); }
    }
    static int Install() {
        if (Assembly.GetExecutingAssembly().GetManifestResourceInfo("app.zip") == null) throw new Exception("To remove Golf Sim Vision, use Installed apps in Windows Settings.");
        CheckClosed();
        if (Directory.Exists(dir) && Directory.EnumerateFileSystemEntries(dir).Any() && !Ours(dir))
            throw new Exception("This folder holds other files, so nothing was changed:\n" + dir);
        bool desktop = true, open = true;
        if (!quiet) using (var f = new Form { Text = App + " Setup", ClientSize = new Size(470, 235), FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false, StartPosition = FormStartPosition.CenterScreen, Font = new Font("Segoe UI", 10), Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath) }) {
            var words = new Label { Left = 20, Top = 18, Width = 430, Height = 88, Text = (Ours(dir) ? "Update " : "Install ") + App + " " + Version + " for this Windows account.\n\nFolder: " + dir + "\nYour setup and calibration are kept when you update." };
            var d = new CheckBox { Left = 22, Top = 112, Width = 420, Text = "Add a desktop shortcut", Checked = true };
            var o = new CheckBox { Left = 22, Top = 140, Width = 420, Text = "Open " + App + " when finished", Checked = true };
            var ok = new Button { Left = 250, Top = 186, Width = 95, Height = 32, Text = "Install", DialogResult = DialogResult.OK };
            var no = new Button { Left = 355, Top = 186, Width = 95, Height = 32, Text = "Cancel", DialogResult = DialogResult.Cancel };
            f.Controls.AddRange(new Control[] { words, d, o, ok, no }); f.AcceptButton = ok; f.CancelButton = no;
            if (f.ShowDialog() != DialogResult.OK) return 2;
            desktop = d.Checked; open = o.Checked;
        }
        string fresh = dir + ".new", old = dir + ".old";
        foreach (var left in new[] { fresh, old }) if (Directory.Exists(left)) Directory.Delete(left, true);
        Directory.CreateDirectory(fresh);
        Cursor.Current = Cursors.WaitCursor;
        using (var data = Assembly.GetExecutingAssembly().GetManifestResourceStream("app.zip"))
        using (var zip = new ZipArchive(data)) zip.ExtractToDirectory(fresh);
        if (!Ours(fresh)) throw new Exception("The installer is incomplete. Download it again.");
        // Swap whole folders, so a failure leaves the previous version working.
        if (Directory.Exists(dir)) Retry(() => Directory.Move(dir, old));
        try { Retry(() => Directory.Move(fresh, dir)); }
        catch { if (Directory.Exists(old) && !Directory.Exists(dir)) Directory.Move(old, dir); throw; }
        // Keep anything the user added to the folder.
        if (Directory.Exists(old)) foreach (var path in Directory.GetFileSystemEntries(old)) {
            var name = Path.GetFileName(path); var to = Path.Combine(dir, name);
            if (Files.Contains(name) || name == "_internal" || File.Exists(to) || Directory.Exists(to)) continue;
            Directory.Move(path, to);
        }
        try { if (Directory.Exists(old)) Directory.Delete(old, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        foreach (var link in Links(desktop)) Shortcut(link);
        if (links == null) using (var k = Registry.CurrentUser.CreateSubKey(Key)) {
            k.SetValue("DisplayName", App); k.SetValue("DisplayVersion", Version); k.SetValue("DisplayIcon", Exe);
            k.SetValue("InstallLocation", dir); k.SetValue("NoModify", 1); k.SetValue("NoRepair", 1);
            k.SetValue("UninstallString", "\"" + Path.Combine(dir, "Uninstall.exe") + "\" /uninstall \"/dir=" + dir + "\"");
            k.SetValue("EstimatedSize", (int)(new DirectoryInfo(dir).EnumerateFiles("*", SearchOption.AllDirectories).Sum(x => x.Length) / 1024));
        }
        if (open && !quiet) Process.Start(new ProcessStartInfo(Exe) { WorkingDirectory = dir });
        return 0;
    }
    static void Retry(Action move) {
        // Antivirus often holds new files for a moment.
        for (int i = 0; ; i++) try { move(); return; } catch (IOException) { if (i > 20) throw; Thread.Sleep(300); } catch (UnauthorizedAccessException) { if (i > 20) throw; Thread.Sleep(300); }
    }
    static string[] Links(bool desktop) {
        if (links != null) return new[] { Path.Combine(links, App + ".lnk") };
        var start = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), App + ".lnk");
        return desktop ? new[] { start, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), App + ".lnk") } : new[] { start };
    }
    static dynamic Link(string path) { dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell")); return shell.CreateShortcut(path); }
    static bool Mine(string path) { return File.Exists(path) && string.Equals((string)Link(path).TargetPath, Exe, StringComparison.OrdinalIgnoreCase); }
    static void Shortcut(string path) {
        // Leave a shortcut with the same name alone if it opens something else.
        if (File.Exists(path) && !Mine(path)) path = path.Replace(".lnk", " app.lnk");
        dynamic s = Link(path); s.TargetPath = Exe; s.WorkingDirectory = dir; s.IconLocation = Exe + ",0"; s.Description = "Floor guides for a golf simulator"; s.Save();
    }
    static int Remove() {
        if (!Ours(dir)) throw new Exception("Golf Sim Vision is not in this folder:\n" + dir);
        CheckClosed();
        if (!quiet && MessageBox.Show("Remove " + App + "?\n\nYour setup and calibration stay on this PC, in case you install it again.", App, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return 2;
        foreach (var link in Links(true)) foreach (var path in new[] { link, link.Replace(".lnk", " app.lnk") }) if (Mine(path)) File.Delete(path);
        // Only remove what was installed. Anything else in the folder stays.
        Directory.Delete(Path.Combine(dir, "_internal"), true);
        foreach (var name in Files) if (name != "Uninstall.exe") File.Delete(Path.Combine(dir, name));
        if (links == null) Registry.CurrentUser.DeleteSubKeyTree(Key, false);
        Say(App + " was removed.", MessageBoxIcon.Information);
        // A running program cannot delete itself, so a short command does it afterwards.
        Process.Start(new ProcessStartInfo("cmd.exe", "/d /c ping -n 3 127.0.0.1 >nul & del \"" + Path.Combine(dir, "Uninstall.exe") + "\" & rd \"" + dir + "\"") { CreateNoWindow = true, UseShellExecute = false, WorkingDirectory = Path.GetTempPath() });
        return 0;
    }
}
