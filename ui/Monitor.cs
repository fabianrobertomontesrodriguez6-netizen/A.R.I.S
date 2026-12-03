using System.Text;

namespace Aris;

/// <summary>Un disco montado: cómo lo llamo, dónde está montado y cuánto ocupa.</summary>
public sealed record Disco(string Nombre, string Montaje, double Usado, double Total);

/// <summary>Una foto del equipo y de ARIS. Los porcentajes van de 0 a 1; la memoria, en bytes.</summary>
public sealed record Medida(
    double Cpu, double[] Nucleos, double RamUsada, double RamTotal,
    string Gpu, double GpuCarga, string GpuDetalle,
    IReadOnlyList<Disco> Discos, double RedBajada, double RedSubida,
    int? ArisPid, double ArisCpu, double ArisRam, double OidoRam);

/// <summary>Lee el equipo desde /proc y /sys (Linux), sin instalar nada y sin permisos de root.
/// La GPU integrada de Intel no publica su «% de uso» sin root: se mide por su frecuencia actual frente a la máxima,
/// que sube cuando trabaja. Una AMD sí lo publica (gpu_busy_percent) y una NVIDIA lo da nvidia-smi.</summary>
public sealed class Monitor
{
    long[]? _cpuAntes;
    long[][]? _nucleosAntes;
    long _rx, _tx;
    DateTime _redAntes;
    long _arisTicksAntes;
    DateTime _arisAntes;
    int? _arisPid, _oidoPid;
    DateTime _buscadoPid = DateTime.MinValue;
    readonly string _gpuNombre;
    readonly string? _gpuDir;
    static readonly double TicksPorSegundo = 100.0;   // USER_HZ en Linux

    public Monitor()
    {
        (_gpuNombre, _gpuDir) = BuscarGpu();
    }

    public Medida Medir()
    {
        var (cpu, nucleos) = Cpu();
        var (usada, total) = Ram();
        var (carga, detalle) = Gpu();
        var (baja, sube) = Red();
        if (DateTime.Now - _buscadoPid > TimeSpan.FromSeconds(8) || (_arisPid is int p && !Directory.Exists($"/proc/{p}")))
            BuscarAris();
        var (arisCpu, arisRam) = Proceso(_arisPid);
        var oidoRam = _oidoPid is int o ? Rss(o) : 0;
        return new Medida(cpu, nucleos, usada, total, _gpuNombre, carga, detalle, Discos(), baja, sube,
            _arisPid, arisCpu, arisRam, oidoRam);
    }

    // --- CPU ------------------------------------------------------------------------------------------------
    (double, double[]) Cpu()
    {
        var lineas = Leer("/proc/stat").Split('\n').Where(l => l.StartsWith("cpu")).ToArray();
        if (lineas.Length == 0) return (0, Array.Empty<double>());
        var total = Campos(lineas[0]);
        var nucleos = lineas.Skip(1).Select(Campos).ToArray();
        var uso = Uso(total, _cpuAntes);
        var usos = nucleos.Select((n, i) => Uso(n, _nucleosAntes != null && i < _nucleosAntes.Length ? _nucleosAntes[i] : null))
            .ToArray();
        _cpuAntes = total;
        _nucleosAntes = nucleos;
        return (uso, usos);
    }

    static long[] Campos(string linea) =>
        linea.Split(' ', StringSplitOptions.RemoveEmptyEntries).Skip(1).Select(long.Parse).ToArray();

    static double Uso(long[] ahora, long[]? antes)
    {
        if (antes == null || antes.Length != ahora.Length) return 0;
        long Libre(long[] c) => c[3] + (c.Length > 4 ? c[4] : 0);     // idle + iowait
        var total = ahora.Sum() - antes.Sum();
        var libre = Libre(ahora) - Libre(antes);
        return total <= 0 ? 0 : Math.Clamp(1.0 - (double)libre / total, 0, 1);
    }

    // --- RAM ------------------------------------------------------------------------------------------------
    static (double, double) Ram()
    {
        double total = 0, disponible = 0;
        foreach (var l in Leer("/proc/meminfo").Split('\n'))
        {
            if (l.StartsWith("MemTotal:")) total = Kb(l);
            else if (l.StartsWith("MemAvailable:")) disponible = Kb(l);
        }
        return (total - disponible, total);
    }

    static double Kb(string linea)
    {
        var partes = linea.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        return partes.Length > 1 && double.TryParse(partes[1], out var v) ? v * 1024 : 0;
    }

    // --- GPU ------------------------------------------------------------------------------------------------
    static (string, string?) BuscarGpu()
    {
        foreach (var dir in Directory.Exists("/sys/class/drm") ? Directory.GetDirectories("/sys/class/drm", "card?") : [])
        {
            var vendor = Leer(Path.Combine(dir, "device", "vendor")).Trim();
            var nombre = vendor switch
            {
                "0x8086" => "Intel (integrada)",
                "0x1002" => "AMD",
                "0x10de" => "NVIDIA",
                _ => "GPU",
            };
            return (nombre, dir);
        }
        return ("Sin GPU detectada", null);
    }

    (double, string) Gpu()
    {
        if (_gpuDir == null) return (0, "—");
        var ocupada = Leer(Path.Combine(_gpuDir, "device", "gpu_busy_percent")).Trim();
        if (double.TryParse(ocupada, out var pct)) return (pct / 100, $"{pct:0} % de uso");
        var actual = Leer(Path.Combine(_gpuDir, "gt_act_freq_mhz")).Trim();
        var maxima = Leer(Path.Combine(_gpuDir, "gt_max_freq_mhz")).Trim();
        var minima = Leer(Path.Combine(_gpuDir, "gt_min_freq_mhz")).Trim();
        if (double.TryParse(actual, out var a) && double.TryParse(maxima, out var m) && m > 0)
        {
            double.TryParse(minima, out var n);
            var carga = m > n ? Math.Clamp((a - n) / (m - n), 0, 1) : a / m;
            return (carga, $"{a:0} / {m:0} MHz");
        }
        return (0, "sin datos de uso");
    }

    // --- red ------------------------------------------------------------------------------------------------
    (double, double) Red()
    {
        long rx = 0, tx = 0;
        foreach (var l in Leer("/proc/net/dev").Split('\n').Skip(2))
        {
            var dos = l.Split(':', 2);
            if (dos.Length < 2 || dos[0].Trim() == "lo") continue;
            var c = dos[1].Split(' ', StringSplitOptions.RemoveEmptyEntries);
            if (c.Length < 9) continue;
            rx += long.Parse(c[0]);
            tx += long.Parse(c[8]);
        }
        var ahora = DateTime.UtcNow;
        var s = (ahora - _redAntes).TotalSeconds;
        var resultado = _redAntes == default || s <= 0 ? (0.0, 0.0) : ((rx - _rx) / s, (tx - _tx) / s);
        _rx = rx;
        _tx = tx;
        _redAntes = ahora;
        return resultado;
    }

    // --- discos ---------------------------------------------------------------------------------------------
    static IReadOnlyList<Disco> Discos()
    {
        var salida = new List<Disco>();
        var vistos = new HashSet<string>();
        foreach (var l in Leer("/proc/mounts").Split('\n'))
        {
            var c = l.Split(' ');
            if (c.Length < 3 || !c[0].StartsWith("/dev/") || c[0].StartsWith("/dev/loop")) continue;
            if (c[2] is "squashfs" or "iso9660" || !vistos.Add(c[0])) continue;
            var montaje = c[1].Replace("\\040", " ");
            if (montaje.StartsWith("/boot") || montaje.StartsWith("/snap")) continue;
            try
            {
                var d = new DriveInfo(montaje);
                if (d.TotalSize <= 0) continue;
                var nombre = montaje == "/" ? "Sistema" : Path.GetFileName(montaje.TrimEnd('/'));
                salida.Add(new Disco(nombre, montaje, d.TotalSize - d.AvailableFreeSpace, d.TotalSize));
            }
            catch (Exception) { }
        }
        return salida;
    }

    // --- el proceso de ARIS ---------------------------------------------------------------------------------
    void BuscarAris()
    {
        _buscadoPid = DateTime.Now;
        _arisPid = _oidoPid = null;
        foreach (var dir in Directory.GetDirectories("/proc"))
        {
            var nombre = Path.GetFileName(dir);
            if (!int.TryParse(nombre, out var pid)) continue;
            var cmd = Leer(Path.Combine(dir, "cmdline")).Replace('\0', ' ');
            if (!cmd.Contains("-m aris ")) continue;
            if (cmd.Contains(" servir")) _arisPid = pid;
            else if (cmd.Contains(" escuchar")) _oidoPid = pid;
        }
    }

    (double, double) Proceso(int? pid)
    {
        if (pid is not int p) return (0, 0);
        var stat = Leer($"/proc/{p}/stat");
        var cierre = stat.LastIndexOf(')');
        if (cierre < 0) return (0, 0);
        var c = stat[(cierre + 2)..].Split(' ');
        if (c.Length < 13) return (0, 0);
        var ticks = long.Parse(c[11]) + long.Parse(c[12]);
        var ahora = DateTime.UtcNow;
        var s = (ahora - _arisAntes).TotalSeconds;
        var cpu = _arisAntes == default || s <= 0 || ticks < _arisTicksAntes
            ? 0 : (ticks - _arisTicksAntes) / TicksPorSegundo / s / Math.Max(1, Environment.ProcessorCount);
        _arisTicksAntes = ticks;
        _arisAntes = ahora;
        return (Math.Clamp(cpu, 0, 1), Rss(p));
    }

    static double Rss(int pid)
    {
        foreach (var l in Leer($"/proc/{pid}/status").Split('\n'))
            if (l.StartsWith("VmRSS:")) return Kb(l);
        return 0;
    }

    static string Leer(string ruta)
    {
        try { return File.ReadAllText(ruta, Encoding.UTF8); }
        catch (Exception) { return ""; }
    }

    public static string Bytes(double b) => b switch
    {
        >= 1L << 40 => $"{b / (1L << 40):0.0} TB",
        >= 1L << 30 => $"{b / (1L << 30):0.0} GB",
        >= 1L << 20 => $"{b / (1L << 20):0} MB",
        >= 1L << 10 => $"{b / (1L << 10):0} KB",
        _ => $"{b:0} B",
    };
}
