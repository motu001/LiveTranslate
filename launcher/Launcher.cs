using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Windows.Forms;

internal static class Launcher
{
    private static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    private static bool Chinese { get { return System.Globalization.CultureInfo.CurrentUICulture.Name.StartsWith("zh"); } }
    private static string Text(string zh, string en) { return Chinese ? zh : en; }

    [STAThread]
    private static int Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        try
        {
            string python = Path.Combine(Root, @".venv\Scripts\pythonw.exe");
            string ready = Path.Combine(Root, @".venv\.livetranslate-ready");
            if (!File.Exists(python) || !File.Exists(ready))
            {
                string bootstrap = Path.Combine(Root, "bootstrap.ps1");
                if (!File.Exists(bootstrap))
                {
                    MessageBox.Show(Text("运行环境尚未安装或安装未完成。请先运行 install.bat，然后再次打开 LiveTranslate.exe。", "Environment missing or setup is incomplete. Run install.bat first, then open LiveTranslate.exe again."), "LiveTranslate", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return 1;
                }
                if (MessageBox.Show(Text("首次启动需要下载 Python 和依赖，可能需要几分钟。现在安装吗？", "First launch needs to download Python and dependencies. This may take several minutes. Install now?"), "LiveTranslate", MessageBoxButtons.OKCancel, MessageBoxIcon.Information) != DialogResult.OK) return 0;
                using (SetupWindow setup = new SetupWindow(bootstrap))
                    if (setup.ShowDialog() != DialogResult.OK) return 1;
                if (!File.Exists(python) || !File.Exists(ready)) throw new InvalidOperationException("Setup did not produce a verified environment.");
            }
            string entry = Path.Combine(Root, "launch_gui.pyw");
            if (!File.Exists(entry)) throw new FileNotFoundException("launch_gui.pyw is missing.");
            ProcessStartInfo start = new ProcessStartInfo(python, "\"" + entry + "\"");
            start.WorkingDirectory = Root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            using (Process process = Process.Start(start))
            {
                process.WaitForExit();
                if (process.ExitCode != 0)
                    MessageBox.Show(Text("程序未能正常启动或运行时发生错误。请查看软件目录下 logs 文件夹中的最新日志。", "LiveTranslate could not start or exited with an error. See the latest log in the app's logs folder."), "LiveTranslate", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return process.ExitCode;
            }
        }
        catch (Exception error)
        {
            MessageBox.Show(Text("无法启动 LiveTranslate：", "Unable to start LiveTranslate: ") + error.Message, "LiveTranslate", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    private sealed class SetupWindow : Form
    {
        private readonly TextBox output = new TextBox();
        private readonly Button close = new Button();
        private readonly ProgressBar progress = new ProgressBar();
        private readonly string script;
        private StreamWriter log;
        private Process process;
        private bool finished;

        internal SetupWindow(string scriptPath)
        {
            script = scriptPath;
            Text = TextFor("LiveTranslate · 首次安装", "LiveTranslate · First-run setup");
            Font = new Font("Segoe UI", 10);
            Size = new Size(760, 500);
            MinimumSize = new Size(560, 360);
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.FromArgb(245, 245, 244);
            Label heading = new Label { Text = TextFor("正在准备运行环境，请稍候…", "Preparing the environment, please wait…"), Dock = DockStyle.Top, Height = 48, Padding = new Padding(16, 14, 0, 0) };
            output.Multiline = true; output.ReadOnly = true; output.ScrollBars = ScrollBars.Vertical; output.Dock = DockStyle.Fill;
            output.BackColor = Color.White; output.Font = new Font("Consolas", 9);
            progress.Style = ProgressBarStyle.Marquee; progress.Dock = DockStyle.Bottom; progress.Height = 12;
            close.Text = TextFor("安装中…", "Installing…"); close.Enabled = false; close.Dock = DockStyle.Bottom; close.Height = 40;
            close.Click += delegate { DialogResult = DialogResult.Cancel; Close(); };
            Controls.Add(output); Controls.Add(heading); Controls.Add(progress); Controls.Add(close);
            Shown += delegate { BeginSetup(); };
            FormClosing += delegate(object sender, FormClosingEventArgs e) { if (!finished) e.Cancel = true; };
        }
        private string TextFor(string zh, string en) { return Launcher.Text(zh, en); }
        private void Append(string line)
        {
            if (line == null) return;
            BeginInvoke((Action)delegate { output.AppendText(line + Environment.NewLine); log.WriteLine(line); log.Flush(); });
        }
        private void BeginSetup()
        {
            try
            {
                string logs = Path.Combine(Root, "logs"); Directory.CreateDirectory(logs);
                log = new StreamWriter(Path.Combine(logs, "setup_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".log"), false, System.Text.Encoding.UTF8);
                ProcessStartInfo start = new ProcessStartInfo("powershell.exe", "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" + script + "\"");
                start.WorkingDirectory = Root; start.UseShellExecute = false; start.CreateNoWindow = true;
                start.RedirectStandardOutput = true; start.RedirectStandardError = true;
                process = new Process { StartInfo = start };
                process.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e) { Append(e.Data); };
                process.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e) { Append(e.Data); };
                process.Start(); process.BeginOutputReadLine(); process.BeginErrorReadLine();
                Thread worker = new Thread(delegate()
                {
                    process.WaitForExit();
                    BeginInvoke((Action)delegate
                    {
                        finished = true; progress.Style = ProgressBarStyle.Blocks; log.Dispose();
                        if (process.ExitCode == 0) { DialogResult = DialogResult.OK; Close(); }
                        else { output.AppendText(TextFor("\r\n安装失败。请查看 logs 中的安装日志，再重试。", "\r\nSetup failed. Check the setup log in logs and try again.")); close.Text = TextFor("关闭", "Close"); close.Enabled = true; }
                        process.Dispose();
                    });
                });
                worker.IsBackground = true; worker.Start();
            }
            catch (Exception error)
            {
                finished = true; if (log != null) log.Dispose();
                output.AppendText(error.Message); close.Text = TextFor("关闭", "Close"); close.Enabled = true; progress.Style = ProgressBarStyle.Blocks;
            }
        }
    }
}
