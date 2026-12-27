// SPDX-License-Identifier: AGPL-3.0-only
// Disposable WebView2 comparison host for docs/proposals/client-layout.html.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
class Comparison : Form {
    WebView2 view = new WebView2();
    Stopwatch elapsed = Stopwatch.StartNew();
    CoreWebView2Environment env;
    Timer timer = new Timer();
    int status = 1;
    void Sample(){
        var p=Process.GetCurrentProcess();
        long bytes=p.PrivateMemorySize64;
        double cpu=p.TotalProcessorTime.TotalSeconds;
        int count=1;
        foreach(var item in env.GetProcessInfos()) {
            try {
                using(var child=Process.GetProcessById(item.ProcessId)){
                    bytes+=child.PrivateMemorySize64;
                    cpu+=child.TotalProcessorTime.TotalSeconds;
                    count++;
                }
            } catch (ArgumentException){}
        }
        File.AppendAllText("memory.csv",string.Format(System.Globalization.CultureInfo.InvariantCulture,
            "{0:F3},{1:F2},{2:F3},{3}\n",elapsed.Elapsed.TotalSeconds,bytes/1048576.0,cpu,count));
    }
    async void Run(object sender,EventArgs e) {
        try {
            var options=new CoreWebView2EnvironmentOptions("--disable-background-networking --disable-sync --disable-component-update --no-first-run --disable-renderer-backgrounding --disable-background-timer-throttling --disable-features=CalculateNativeWinOcclusion");
            env=await CoreWebView2Environment.CreateAsync(null,Path.GetFullPath("isolated-webview"),options);
            await view.EnsureCoreWebView2Async(env);
            var core=view.CoreWebView2;
            core.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
            core.WebResourceRequested+=(s,a)=>{
                if(a.Request.Uri.StartsWith("http",StringComparison.OrdinalIgnoreCase))
                    a.Response=env.CreateWebResourceResponse(null,403,"Offline","");
            };
            core.WebMessageReceived+=(s,a)=>{
                string msg=a.TryGetWebMessageAsString();
                if(msg=="started"){
                    File.WriteAllText("started.txt",env.BrowserVersionString+" "+elapsed.ElapsedMilliseconds);
                    Sample();
                } else {
                    File.WriteAllText("result.csv",msg);
                    Sample();status=msg.StartsWith("ERROR")?2:0;Close();
                }
            };
            File.WriteAllText("memory.csv","");
            timer.Interval=350;
            timer.Tick+=(s,a)=>{if(elapsed.Elapsed.TotalSeconds>40){Close();return;}Sample();};
            timer.Start();
            core.NavigateToString(File.ReadAllText("layout.html").Replace("</body>","<script>"+File.ReadAllText("baseline.js")+"</script></body>"));
        } catch(Exception ex) { File.WriteAllText("error.txt",ex.ToString());Close(); }
    }
    [STAThread] public static int Main(){
        Application.EnableVisualStyles();var app=new Comparison();
        app.StartPosition=FormStartPosition.Manual;app.Location=new Point(-24000,-24000);
        app.ClientSize=new Size(1380,894);app.ShowInTaskbar=false;
        app.view.Dock=DockStyle.Fill;app.Controls.Add(app.view);
        app.Load+=app.Run;
        Application.Run(app);
        return app.status;
    }
}
