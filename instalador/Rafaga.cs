// Rafaga.exe, lo que abre Windows en la versión de Microsoft Store (un paquete necesita un .exe propio): arranca la app
// con el Python del paquete, igual que el acceso directo del instalador, y espera a que termine.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;

[assembly: AssemblyTitle("Ráfaga Studio")]
[assembly: AssemblyProduct("Ráfaga Studio")]
[assembly: AssemblyCompany("Santo Montilla")]
[assembly: AssemblyVersion("{VERSION}")]

static class Rafaga
{
    [STAThread]
    static int Main()
    {
        string app = AppDomain.CurrentDomain.BaseDirectory;
        var inicio = new ProcessStartInfo(Path.Combine(app, @"python\tools\pythonw.exe"),
                                          "-s -E \"" + Path.Combine(app, "app.py") + "\"");
        inicio.UseShellExecute = false;
        inicio.WorkingDirectory = app;
        using (Process proceso = Process.Start(inicio))
        {
            proceso.WaitForExit();
            return proceso.ExitCode;
        }
    }
}
