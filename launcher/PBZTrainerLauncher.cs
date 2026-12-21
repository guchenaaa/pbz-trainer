using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("影之刃零修改器")]
[assembly: AssemblyDescription("影之刃零修改器")]
[assembly: AssemblyCompany("信仰小猪")]
[assembly: AssemblyProduct("影之刃零修改器")]
[assembly: AssemblyCopyright("作者：信仰小猪　未经许可禁止私自售卖")]

class PBZTrainerLauncher
{
    [STAThread]
    static int Main()
    {
        try
        {
            string app = AppDomain.CurrentDomain.BaseDirectory;
            string python = Path.Combine(app, "python", "pythonw.exe");
            string script = Path.Combine(app, "manager.py");
            if (!File.Exists(python) || !File.Exists(script))
            {
                MessageBox.Show("找不到程序运行文件，请完整解压压缩包后再运行。", "影之刃零修改器",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
            ProcessStartInfo info = new ProcessStartInfo();
            info.FileName = python;
            info.Arguments = "\"" + script + "\"";
            info.WorkingDirectory = app;
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            Process.Start(info);
            return 0;
        }
        catch (Exception ex)
        {
            MessageBox.Show("启动失败：" + ex.Message, "影之刃零修改器",
                MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
