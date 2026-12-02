using System.Diagnostics;
using System.Net.Sockets;
using System.Text;
using System.Text.Json.Nodes;

namespace Aris;

/// <summary>Arranca el núcleo y el oído (Python) si hace falta y habla con el núcleo por el socket.</summary>
public sealed class Motor : IDisposable
{
    public event Action<JsonNode>? Mensaje;       // llega en un hilo de fondo
    public event Action<bool>? Conexion;

    readonly string _datos;
    readonly string _socket;
    readonly string? _raiz;
    Process? _nucleo, _oido;
    Socket? _s;
    readonly object _envio = new();
    volatile bool _cerrando;
    volatile bool _quiereMicrofono;

    public Motor()
    {
        _raiz = BuscarRaiz();
        // ARIS es portátil: sus datos viven en su carpeta (datos/usuario), esté en el disco que esté.
        _datos = Environment.GetEnvironmentVariable("ARIS_DATOS")
            ?? (_raiz != null ? Path.Combine(_raiz, "datos", "usuario")
                : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".local", "share", "aris"));
        _socket = Environment.GetEnvironmentVariable("ARIS_SOCKET") ?? Path.Combine(
            Environment.GetEnvironmentVariable("XDG_RUNTIME_DIR") ?? Path.GetTempPath(), "aris.sock");
    }

    public bool MicrofonoActivo => _oido is { HasExited: false };

    /// <summary>Carpeta del proyecto: la que contiene core/aris. Se busca desde el binario hacia arriba.</summary>
    static string? BuscarRaiz()
    {
        var env = Environment.GetEnvironmentVariable("ARIS_HOME");
        if (env != null && Directory.Exists(Path.Combine(env, "core", "aris"))) return env;
        foreach (var inicio in new[] { Path.GetDirectoryName(Environment.ProcessPath), AppContext.BaseDirectory })
            for (var d = inicio; !string.IsNullOrEmpty(d); d = Path.GetDirectoryName(d))
                if (Directory.Exists(Path.Combine(d, "core", "aris"))) return d;
        return null;
    }

    public async Task<string?> IniciarAsync()
    {
        if (!Conectar())
        {
            if (_raiz == null)
                return "No encuentro la carpeta core/aris junto al programa.";
            _nucleo = Lanzar("servir", "nucleo.log");
            // Hasta 3 minutos: el primer arranque tras muchos cambios puede tardar (antes eran 20 s y se rendía).
            for (var i = 0; i < 900 && !Conectar(); i++)
            {
                if (_nucleo.HasExited)
                    return $"El núcleo no arrancó. Mira {Path.Combine(_datos, "nucleo.log")}";
                await Task.Delay(200);
            }
            if (_s == null) return "El núcleo no respondió a tiempo.";
        }
        Conexion?.Invoke(true);
        _ = Task.Run(Leer);
        return null;
    }

    /// <summary>Se perdió el socket: el núcleo se está recargando (mismo proceso, código nuevo) o se cayó.
    /// La ventana no se cierra: espera, y si el núcleo murió lo vuelve a lanzar. Reintenta para siempre.</summary>
    async Task Reconectar()
    {
        var espera = 300;
        var muertes = 0;
        var desde = Stopwatch.StartNew();
        while (!_cerrando)
        {
            if (Conectar())
            {
                Conexion?.Invoke(true);
                _ = Task.Run(Leer);
                // El oído habla con el núcleo por el mismo socket: si se quedó sin él, vuelve a lanzarlo.
                if (_quiereMicrofono && !MicrofonoActivo && _raiz != null)
                {
                    await Task.Delay(1500);
                    if (!_cerrando && _quiereMicrofono && !MicrofonoActivo) _oido = Lanzar("escuchar", "oido.log");
                }
                return;
            }
            // Si lo lanzó esta ventana y ya no existe, se relanza. Si era de otro (la consola), se le dan 20 s.
            // Si sigue vivo pero lleva 4 minutos sin aceptar conexiones (colgado), se reinicia.
            if (_nucleo is { HasExited: false } && desde.Elapsed.TotalSeconds > 240)
            {
                try { _nucleo.Kill(entireProcessTree: true); _nucleo.WaitForExit(5000); }
                catch (Exception) { }
                desde.Restart();
            }
            var muerto = _nucleo != null ? _nucleo.HasExited : desde.Elapsed.TotalSeconds > 20;
            if (_raiz != null && muerto)
            {
                if (_nucleo != null) muertes++;
                // Si se cae nada más arrancar varias veces seguidas, no insistir tan rápido.
                await Task.Delay(Math.Min(30000, 1000 * muertes * muertes));
                if (_cerrando) return;
                _nucleo = Lanzar("servir", "nucleo.log", anadir: true);
            }
            await Task.Delay(espera);
            espera = Math.Min(espera * 2, 2000);
        }
    }

    Process Lanzar(string orden, string registro, bool anadir = false)
    {
        Directory.CreateDirectory(_datos);
        // El Python portátil de ARIS (voz, oído, libros), dentro de su carpeta; si falta, el del sistema.
        var portatil = Path.Combine(_raiz!, "sistema", "linux-x64", "python", "bin", "python3");
        var info = new ProcessStartInfo(File.Exists(portatil) ? portatil : "python3")
        {
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            WorkingDirectory = _raiz!,
        };
        info.ArgumentList.Add("-u");
        info.ArgumentList.Add("-m");
        info.ArgumentList.Add("aris");
        info.ArgumentList.Add(orden);
        info.Environment["PYTHONPATH"] = Path.Combine(_raiz!, "core");
        info.Environment["PYTHONDONTWRITEBYTECODE"] = "1";
        info.Environment["ARIS_PADRE"] = Environment.ProcessId.ToString();
        var p = Process.Start(info)!;
        // Al relanzar tras una caída se añade al registro: así queda la causa de la caída anterior.
        var log = new StreamWriter(new FileStream(Path.Combine(_datos, registro), anadir ? FileMode.Append : FileMode.Create,
            FileAccess.Write, FileShare.ReadWrite), new UTF8Encoding(false)) { AutoFlush = true };
        if (anadir) log.WriteLine($"--- {DateTime.Now:HH:mm:ss} la ventana vuelve a lanzar el núcleo ---");
        void Anotar(object _, DataReceivedEventArgs e) { if (e.Data != null) lock (log) log.WriteLine(e.Data); }
        p.OutputDataReceived += Anotar;
        p.ErrorDataReceived += Anotar;
        p.BeginOutputReadLine();
        p.BeginErrorReadLine();
        return p;
    }

    bool Conectar()
    {
        var s = new Socket(AddressFamily.Unix, SocketType.Stream, ProtocolType.Unspecified);
        try
        {
            s.Connect(new UnixDomainSocketEndPoint(_socket));
            _s = s;
            return true;
        }
        catch (SocketException)
        {
            s.Dispose();
            return false;
        }
    }

    async Task Leer()
    {
        try
        {
            using var lector = new StreamReader(new NetworkStream(_s!), Encoding.UTF8);
            while (await lector.ReadLineAsync() is { } linea)
            {
                JsonNode? m = null;
                try { m = JsonNode.Parse(linea); } catch (System.Text.Json.JsonException) { }
                if (m?["tipo"] != null) Mensaje?.Invoke(m);
            }
        }
        catch (IOException) { }
        catch (ObjectDisposedException) { }
        catch (SocketException) { }
        if (_cerrando) return;
        try { _s?.Dispose(); } catch (SocketException) { }
        _s = null;
        Conexion?.Invoke(false);
        await Reconectar();
    }

    public void Enviar(string tipo, JsonObject datos)
    {
        var m = new JsonObject
        {
            ["id"] = Guid.NewGuid().ToString("N")[..12],
            ["tipo"] = tipo,
            ["origen"] = "ui",
            ["datos"] = datos,
        };
        var bytes = Encoding.UTF8.GetBytes(m.ToJsonString() + "\n");
        try { lock (_envio) _s?.Send(bytes); }
        catch (SocketException) { }
        catch (ObjectDisposedException) { }
    }

    public void Decir(string texto) => Enviar("texto_oido", new JsonObject { ["texto"] = texto });

    public void Aprobar(int pendiente, bool aprobado) => Enviar("respuesta_aprobacion",
        new JsonObject { ["pendiente"] = pendiente, ["aprobado"] = aprobado });

    public string? Microfono(bool activo)
    {
        _quiereMicrofono = activo;
        if (!activo)
        {
            Matar(ref _oido);
            return null;
        }
        if (MicrofonoActivo) return null;
        if (_raiz == null) return "No encuentro la carpeta core/aris junto al programa.";
        _oido = Lanzar("escuchar", "oido.log");
        return null;
    }

    static void Matar(ref Process? p)
    {
        try { if (p is { HasExited: false }) p.Kill(entireProcessTree: true); }
        catch (InvalidOperationException) { }
        catch (System.ComponentModel.Win32Exception) { }
        p = null;
    }

    public void Dispose()
    {
        if (_cerrando) return;
        _cerrando = true;
        Matar(ref _oido);
        try { _s?.Dispose(); } catch (SocketException) { }
        // El núcleo solo se apaga si lo arrancó esta ventana; con SIGTERM cierra voz y socket.
        if (_nucleo is { HasExited: false })
        {
            try
            {
                Process.Start("kill", $"-TERM {_nucleo.Id}")?.WaitForExit(1000);
                if (!_nucleo.WaitForExit(3000)) _nucleo.Kill(entireProcessTree: true);
            }
            catch (Exception) { Matar(ref _nucleo); }
        }
    }
}
