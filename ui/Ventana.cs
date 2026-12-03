using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;

namespace Aris;

/// <summary>La ventana de ARIS, estilo HUD (pedido de Fabián, 3 dic): a la izquierda el equipo, dónde está mirando
/// ARIS y las dos opciones del último plan; en el centro la esfera; a la derecha la conversación.</summary>
public sealed class Ventana : Window
{
    static readonly Dictionary<string, string> Rotulos = new()
    {
        ["desconectada"] = "Arrancando…",
        ["reposo"] = "En reposo",
        ["escuchando"] = "Te escucho",
        ["pensando"] = "Pensando",
        ["hablando"] = "Hablando",
    };

    readonly Motor _motor = new();
    readonly Monitor _monitor = new();
    readonly Esfera _esfera = new();

    // Conversación (derecha)
    readonly StackPanel _charla = new() { Spacing = 8, Margin = new Thickness(2, 4, 8, 4) };
    readonly StackPanel _pendientes = new() { Spacing = 6, Margin = new Thickness(0, 6, 0, 0) };
    readonly Dictionary<int, Control> _tarjetas = new();
    readonly ScrollViewer _scroll = new();
    readonly TextBox _entrada = new()
    {
        Watermark = "Escribe una orden o di «ARIS»…",
        Background = Tema.Pincel(Color.Parse("#0b1724")),
        BorderBrush = Tema.Pincel(Tema.Cian, 0.35),
        Foreground = Brushes.White,
        FontSize = 13,
    };
    readonly ToggleButton _mic = new() { Content = "MIC", IsChecked = false, IsEnabled = false, FontFamily = Tema.Mono, FontSize = 11 };

    // Sistema (izquierda)
    readonly Grafica _graficaCpu = new();
    readonly Barra _cpu = new("CPU"), _ram = new("RAM"), _gpu = new("GPU");
    readonly TextBlock _red = Tema.Texto("RED  ↓ —  ↑ —", 11, 0.7, mono: true);
    readonly StackPanel _discos = new();
    readonly Barra _arisRam = new("ARIS");
    readonly TextBlock _arisEstado = Tema.Texto("Buscando el núcleo…", 10.5, 0.7, mono: true);
    string? _ultimoAviso;

    // Ubicación y plan (izquierda)
    readonly TextBlock _carpeta = Tema.Texto("—", 12, 0.95, mono: true);
    readonly TextBlock _archivo = Tema.Texto("", 11, 0.85, mono: true, color: Tema.Ambar);
    readonly TextBlock _tema = Tema.Texto("", 11, 0.6);
    readonly StackPanel _listado = new() { Spacing = 1, Margin = new Thickness(0, 6, 0, 0) };
    readonly StackPanel _plan = new() { Spacing = 6 };

    // Código (centro, bajo la esfera): cada archivo que escribe ARIS (o que ve escribir a Fabián o a Claude)
    readonly StackPanel _codigo = new() { Spacing = 8 };
    readonly ScrollViewer _codigoScroll = new() { MaxHeight = 250, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
    Marco? _codigoMarco;

    readonly DispatcherTimer _finHabla = new();
    readonly DispatcherTimer _medir = new() { Interval = TimeSpan.FromSeconds(1.5) };
    readonly DispatcherTimer _vigilarOido = new() { Interval = TimeSpan.FromSeconds(5) };
    int _caidasOido;
    string _estado = "desconectada";

    public Ventana()
    {
        Title = "A.R.I.S";
        Width = 1340;
        Height = 740;
        MinWidth = 1000;
        MinHeight = 600;
        WindowState = WindowState.Maximized;
        Background = new RadialGradientBrush
        {
            GradientStops = { new GradientStop(Color.Parse("#0a1826"), 0), new GradientStop(Tema.Fondo, 1) },
        };

        var raiz = new Grid { ColumnDefinitions = new ColumnDefinitions("330,*,360"), Margin = new Thickness(12) };
        var izquierda = Izquierda();
        var derecha = Derecha();
        var centro = new Grid { RowDefinitions = new RowDefinitions("*,Auto") };
        _codigoScroll.Content = _codigo;
        _codigoMarco = new Marco("Código", _codigoScroll, "—") { Margin = new Thickness(6, 0, 6, 0), IsVisible = false };
        Grid.SetRow(_codigoMarco, 1);
        centro.Children.Add(_esfera);
        centro.Children.Add(_codigoMarco);
        Grid.SetColumn(centro, 1);
        Grid.SetColumn(derecha, 2);
        raiz.Children.Add(izquierda);
        raiz.Children.Add(centro);
        raiz.Children.Add(derecha);
        Content = raiz;

        _entrada.KeyDown += (_, e) =>
        {
            if (e.Key != Key.Enter || string.IsNullOrWhiteSpace(_entrada.Text)) return;
            var texto = _entrada.Text.Trim();
            _entrada.Text = "";
            Hablar(texto);
        };
        _mic.IsCheckedChanged += (_, _) =>
        {
            var error = _motor.Microfono(_mic.IsChecked == true);
            if (error != null) Burbuja(error, mia: false);
        };
        _finHabla.Tick += (_, _) =>
        {
            _finHabla.Stop();
            if (_estado == "hablando") Estado("reposo");
        };
        _medir.Tick += async (_, _) =>
        {
            _medir.Stop();
            try { Pintar(await Task.Run(_monitor.Medir)); }
            catch (Exception) { }
            _medir.Start();
        };
        _medir.Start();
        // Si el oído se cae con el MIC encendido, el botón mentía («encendido» sin escuchar): se relanza, y si
        // vuelve a caerse 3 veces seguidas se apaga el botón y se dice por qué.
        _vigilarOido.Tick += (_, _) =>
        {
            if (_mic.IsChecked != true || _estado == "desconectada") return;
            if (_motor.MicrofonoActivo) { _caidasOido = 0; return; }
            if (++_caidasOido > 3)
            {
                _mic.IsChecked = false;
                Burbuja("El micrófono se me cae al arrancar. Lo apago; el motivo está en datos/usuario/oido.log.", mia: false, aviso: true);
                return;
            }
            var error = _motor.Microfono(true);
            if (error != null) Burbuja(error, mia: false);
        };
        _vigilarOido.Start();

        _motor.Mensaje += m => Dispatcher.UIThread.Post(() => Recibir(m));
        _motor.Conexion += ok => Dispatcher.UIThread.Post(() =>
        {
            Estado(ok ? "reposo" : "desconectada");
            if (ok) _motor.Enviar("pedir_contexto", new JsonObject());
            // No se cierra nada: el núcleo se está actualizando (o se cayó y se vuelve a lanzar solo).
            else _esfera.Estado("desconectada", "Actualizándome… vuelvo en unos segundos");
        });
        Estado("desconectada");
        Opened += async (_, _) =>
        {
            WindowState = WindowState.Maximized;     // en el constructor el gestor de ventanas lo ignora
            var error = await _motor.IniciarAsync();
            if (error != null)
            {
                _esfera.Estado("desconectada", "No pude arrancar");
                Burbuja(error, mia: false);
                return;
            }
            _mic.IsEnabled = true;
            _mic.IsChecked = true;
            _entrada.Focus();
            _motor.Decir("hola");
        };
        Closed += (_, _) => _motor.Dispose();
        AppDomain.CurrentDomain.ProcessExit += (_, _) => _motor.Dispose();   // también con `kill`
    }

    // --- columnas -----------------------------------------------------------------------------------------
    Control Izquierda()
    {
        var sistema = new StackPanel
        {
            Children =
            {
                _cpu, _graficaCpu, _ram, _gpu, _red,
                new Border { Height = 1, Background = Tema.Pincel(Tema.Cian, 0.15), Margin = new Thickness(0, 10, 0, 8) },
                _discos,
            },
        };
        _arisRam.Margin = new Thickness(0, 0, 0, 4);
        sistema.Children.Add(new Border { Height = 1, Background = Tema.Pincel(Tema.Cian, 0.15), Margin = new Thickness(0, 4, 0, 8) });
        sistema.Children.Add(_arisRam);
        sistema.Children.Add(_arisEstado);
        var ubicacion = new ScrollViewer
        {
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            Content = new StackPanel { Spacing = 3, Margin = new Thickness(0, 0, 8, 0), Children = { _carpeta, _archivo, _tema, _listado } },
        };
        _plan.Children.Add(Tema.Texto("Sin plan todavía. Pídeme varias cosas en una frase.", 11, 0.55));
        // Todo a la vista en 1366×768: sistema y plan con su altura; «dónde estoy mirando» se queda con el resto.
        var columna = new Grid { RowDefinitions = new RowDefinitions("Auto,*,Auto"), Margin = new Thickness(0, 0, 10, 0) };
        var paneles = new Control[]
        {
            new Marco("Sistema", sistema), new Marco("Dónde estoy mirando", ubicacion) { MinHeight = 90 },
            new Marco("Plan", new ScrollViewer { Content = _plan, MaxHeight = 230 }) { Margin = new Thickness(0) },
        };
        for (var i = 0; i < paneles.Length; i++)
        {
            Grid.SetRow(paneles[i], i);
            columna.Children.Add(paneles[i]);
        }
        return columna;
    }

    Control Derecha()
    {
        _scroll.Content = _charla;
        var pie = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto"), Margin = new Thickness(0, 8, 0, 0) };
        pie.Children.Add(_entrada);
        Grid.SetColumn(_mic, 1);
        _mic.Margin = new Thickness(6, 0, 0, 0);
        pie.Children.Add(_mic);
        var cuerpo = new DockPanel();
        DockPanel.SetDock(pie, Dock.Bottom);
        DockPanel.SetDock(_pendientes, Dock.Bottom);
        cuerpo.Children.Add(pie);
        cuerpo.Children.Add(_pendientes);
        cuerpo.Children.Add(_scroll);
        var marco = new Marco("Conversación", cuerpo) { Margin = new Thickness(10, 0, 0, 0) };
        return marco;
    }

    // --- sistema ------------------------------------------------------------------------------------------
    void Pintar(Medida m)
    {
        _cpu.Poner(m.Cpu, $"{m.Cpu * 100:0} %", $"CPU · {m.Nucleos.Length} hilos");
        _graficaCpu.Anadir(m.Cpu);
        ToolTip.SetTip(_graficaCpu, string.Join("  ", m.Nucleos.Select((n, i) => $"hilo {i}: {n * 100:0} %")));
        _ram.Poner(m.RamTotal > 0 ? m.RamUsada / m.RamTotal : 0, $"{Monitor.Bytes(m.RamUsada)} / {Monitor.Bytes(m.RamTotal)}");
        _gpu.Poner(m.GpuCarga, m.GpuDetalle, $"GPU · {m.Gpu}");
        _red.Text = $"RED  ↓ {Monitor.Bytes(m.RedBajada)}/s   ↑ {Monitor.Bytes(m.RedSubida)}/s";
        while (_discos.Children.Count < m.Discos.Count) _discos.Children.Add(new Barra(""));
        while (_discos.Children.Count > m.Discos.Count) _discos.Children.RemoveAt(_discos.Children.Count - 1);
        for (var i = 0; i < m.Discos.Count; i++)
        {
            var d = m.Discos[i];
            ((Barra)_discos.Children[i]).Poner(d.Usado / d.Total,
                $"{Monitor.Bytes(d.Usado)} / {Monitor.Bytes(d.Total)}", $"DISCO · {d.Nombre}");
            ToolTip.SetTip(_discos.Children[i], d.Montaje);
        }
        if (m.ArisPid is int pid)
        {
            _arisRam.Poner(m.RamTotal > 0 ? (m.ArisRam + m.OidoRam) / m.RamTotal : 0,
                $"{Monitor.Bytes(m.ArisRam + m.OidoRam)} · CPU {m.ArisCpu * 100:0.0} %", "ARIS · RAM y CPU");
            _arisEstado.Text = $"Núcleo PID {pid} · " +
                               (m.OidoRam > 0 ? $"oído {Monitor.Bytes(m.OidoRam)}" : "oído apagado");
        }
        else
        {
            _arisRam.Poner(0, "—", "ARIS");
            _arisEstado.Text = "El núcleo no está corriendo";
        }
    }

    // --- mensajes del núcleo --------------------------------------------------------------------------------
    void Recibir(JsonNode m)
    {
        var datos = m["datos"];
        var texto = Cadena(datos?["texto"]) ?? "";
        switch (m["tipo"]!.GetValue<string>())
        {
            case "decir":
                // Una orden amarilla manda aviso y respuesta con el mismo texto: en el chat, una sola vez
                if (texto != _ultimoAviso) Burbuja(texto, mia: false);
                _ultimoAviso = null;
                Estado("hablando");
                _finHabla.Stop();
                var hablado = Cadena(datos?["voz"]) ?? texto;
                _finHabla.Interval = TimeSpan.FromSeconds(1 + hablado.Length / 13.0);
                _finHabla.Start();
                break;
            case "texto_oido":
                Burbuja(texto, mia: true);
                break;
            case "estado":
                var e = Cadena(datos?["estado"]) ?? "reposo";
                if (!(e == "reposo" && _estado == "hablando")) Estado(e);
                break;
            case "aviso":
                Burbuja(texto, mia: false, aviso: true);
                _ultimoAviso = texto;
                break;
            case "error":
                Burbuja("Error: " + texto, mia: false, aviso: true);
                break;
            case "pedir_aprobacion":
                Pendiente(datos!["pendiente"]!.GetValue<int>(), Cadena(datos["descripcion"]) ?? "");
                break;
            case "pendiente_cerrado":
                Quitar(datos!["pendiente"]!.GetValue<int>());
                break;
            case "contexto":
                Contexto(datos);
                break;
            case "plan":
                Plan(datos);
                break;
            case "codigo":
                Codigo(datos);
                break;
        }
    }

    static string? Cadena(JsonNode? n) =>
        n is JsonValue v && v.TryGetValue<string>(out var s) ? s : null;

    void Estado(string estado)
    {
        if (!Rotulos.ContainsKey(estado)) return;
        _estado = estado;
        _esfera.Estado(estado, Rotulos[estado]);
    }

    void Hablar(string texto)
    {
        Burbuja(texto, mia: true);
        _motor.Decir(texto);
    }

    // --- dónde está mirando ---------------------------------------------------------------------------------
    void Contexto(JsonNode? d)
    {
        var carpeta = Cadena(d?["carpeta"]);
        var archivo = Cadena(d?["archivo"]);
        var tema = Cadena(d?["tema"]);
        _carpeta.Text = carpeta ?? "—";
        _archivo.Text = archivo != null ? "▸ " + Path.GetFileName(archivo) : "";
        _archivo.IsVisible = archivo != null;
        _tema.Text = tema != null ? $"Tema: {tema}" : "";
        _tema.IsVisible = tema != null;
        _listado.Children.Clear();
        if (carpeta == null || !Directory.Exists(carpeta)) return;
        try
        {
            var dir = new DirectoryInfo(carpeta);
            var entradas = dir.EnumerateDirectories().Where(x => !x.Name.StartsWith('.')).OrderBy(x => x.Name)
                .Cast<FileSystemInfo>()
                .Concat(dir.EnumerateFiles().Where(x => !x.Name.StartsWith('.')).OrderBy(x => x.Name))
                .ToList();
            foreach (var x in entradas.Take(12))
            {
                var esArchivo = archivo != null && x.FullName == archivo;
                var carpetaHija = x is DirectoryInfo;
                _listado.Children.Add(Tema.Texto((carpetaHija ? "▪ " : "  ") + x.Name + (carpetaHija ? "/" : ""), 11,
                    esArchivo ? 1 : carpetaHija ? 0.75 : 0.5, mono: true, color: esArchivo ? Tema.Ambar : Tema.Cian));
            }
            if (entradas.Count > 12)
                _listado.Children.Add(Tema.Texto($"  … y {entradas.Count - 12} más", 10, 0.4, mono: true));
        }
        catch (Exception) { _listado.Children.Add(Tema.Texto("  (no puedo leer esta carpeta)", 10, 0.4, mono: true)); }
    }

    // --- código: el archivo y lo que se hizo en él ------------------------------------------------------------
    void Codigo(JsonNode? d)
    {
        var ruta = Cadena(d?["archivo"]) ?? "";
        var autor = Cadena(d?["autor"]) ?? "ARIS";
        var accion = Cadena(d?["accion"]) ?? "";
        var mas = d?["mas"] is JsonValue m && m.TryGetValue<int>(out var a) ? a : 0;
        var menos = d?["menos"] is JsonValue n && n.TryGetValue<int>(out var b) ? b : 0;
        var color = autor == "ARIS" ? Tema.Cian : autor == "Claude" ? Color.Parse("#d4a5ff") : Tema.Ambar;
        var cabecera = new Grid { ColumnDefinitions = new ColumnDefinitions("Auto,*,Auto") };
        var quien = Tema.Texto(autor.ToUpperInvariant(), 9.5, 0.9, mono: true, color: color);
        quien.LetterSpacing = 1.5;
        quien.Margin = new Thickness(0, 0, 8, 0);
        quien.VerticalAlignment = VerticalAlignment.Center;
        var nombre = Tema.Texto(Path.GetFileName(ruta), 12, 0.95, mono: true, color: Tema.Ambar);
        nombre.TextWrapping = TextWrapping.NoWrap;
        nombre.TextTrimming = TextTrimming.CharacterEllipsis;
        ToolTip.SetTip(nombre, ruta);
        var cuenta = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, VerticalAlignment = VerticalAlignment.Center };
        cuenta.Children.Add(Tema.Texto($"+{mas}", 10.5, 0.9, mono: true, color: Tema.Verde));
        cuenta.Children.Add(Tema.Texto($"−{menos}", 10.5, 0.9, mono: true, color: Tema.Rojo));
        cuenta.Children.Add(Tema.Texto(DateTime.Now.ToString("HH:mm:ss"), 10, 0.45, mono: true));
        Grid.SetColumn(nombre, 1);
        Grid.SetColumn(cuenta, 2);
        cabecera.Children.Add(quien);
        cabecera.Children.Add(nombre);
        cabecera.Children.Add(cuenta);
        var cuerpo = new StackPanel { Spacing = 1 };
        cuerpo.Children.Add(cabecera);
        if (accion != "") cuerpo.Children.Add(Tema.Texto(accion, 11.5, 0.8));
        var lineas = new StackPanel { Margin = new Thickness(0, 4, 0, 0) };
        foreach (var l in d?["lineas"] as JsonArray ?? new JsonArray())
        {
            var t = Cadena(l) ?? "";
            var c = t.StartsWith("+") ? Tema.Verde : t.StartsWith("-") ? Tema.Rojo : t.StartsWith("@@") ? Tema.Cian : Color.Parse("#7f93a8");
            var linea = Tema.Texto(t.Length > 160 ? t[..160] + "…" : t, 10.5, t.StartsWith("@@") ? 0.5 : 0.85, mono: true, color: c);
            linea.TextWrapping = TextWrapping.NoWrap;
            lineas.Children.Add(linea);
        }
        if (lineas.Children.Count > 0) cuerpo.Children.Add(lineas);
        // El último, abierto; los anteriores, solo su cabecera y lo que se hizo.
        foreach (var anterior in _codigo.Children.OfType<Border>())
            if (anterior.Child is StackPanel sp && sp.Children.Count > 2) sp.Children[^1].IsVisible = false;
        _codigo.Children.Insert(0, new Border
        {
            BorderBrush = Tema.Pincel(color, 0.5), BorderThickness = new Thickness(2, 0, 0, 0),
            Background = Tema.Pincel(color, 0.05), Padding = new Thickness(8, 5), Child = cuerpo,
        });
        while (_codigo.Children.Count > 12) _codigo.Children.RemoveAt(_codigo.Children.Count - 1);
        if (_codigoMarco != null)
        {
            _codigoMarco.IsVisible = true;
            _codigoMarco.Derecha.Text = Path.GetFileName(Path.GetDirectoryName(ruta) ?? "");
        }
        _codigoScroll.Offset = new Vector(0, 0);
    }

    // --- plan A / B ---------------------------------------------------------------------------------------
    void Plan(JsonNode? d)
    {
        _plan.Children.Clear();
        var frase = Cadena(d?["frase"]) ?? "";
        var hecho = Cadena(d?["hecho"]) ?? "a";
        _plan.Children.Add(Tema.Texto($"«{frase}»", 11, 0.7));
        var a = d?["a"] as JsonArray;
        var b = d?["b"] as JsonArray;
        _plan.Children.Add(Opcion(hecho == "a" ? "A · HECHA" : "B · HECHA", a, activa: true, boton: null));
        if (b == null)
            _plan.Children.Add(Tema.Texto("B · no hay otra forma con lo que tienes instalado y guardado.", 11, 0.45));
        else
            _plan.Children.Add(Opcion(hecho == "a" ? "B · ALTERNATIVA" : "A · LA DE ANTES", b, activa: false,
                boton: hecho == "a" ? "Usar B" : "Volver a A"));
    }

    Control Opcion(string titulo, JsonArray? pasos, bool activa, string? boton)
    {
        var color = activa ? Tema.Cian : Tema.Ambar;
        var cabecera = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto") };
        var t = Tema.Texto(titulo, 11, 0.95, mono: true, color: color);
        t.LetterSpacing = 1.5;
        t.VerticalAlignment = VerticalAlignment.Center;
        cabecera.Children.Add(t);
        if (boton != null)
        {
            var usar = new Button
            {
                Content = boton, FontSize = 11, Padding = new Thickness(10, 3),
                Background = Tema.Pincel(Tema.Ambar, 0.15), Foreground = Tema.Pincel(Tema.Ambar),
                BorderBrush = Tema.Pincel(Tema.Ambar, 0.6), BorderThickness = new Thickness(1),
            };
            usar.Click += (_, _) => Hablar("usa la opción B");
            Grid.SetColumn(usar, 1);
            cabecera.Children.Add(usar);
        }
        var lista = new StackPanel { Spacing = 3, Margin = new Thickness(0, 6, 0, 0) };
        var n = 1;
        foreach (var p in pasos ?? new JsonArray())
        {
            var ok = p?["ok"] is JsonValue v && v.TryGetValue<bool>(out var bien) ? bien : true;
            var cambia = p?["cambia"] is JsonValue c && c.TryGetValue<bool>(out var x) && x;
            var hace = Cadena(p?["hace"]) ?? Cadena(p?["paso"]) ?? "";
            var marca = activa ? (ok ? "✓" : "✗") : (cambia ? "↻" : "·");
            lista.Children.Add(Tema.Texto($"{n++}. {marca} {hace}", 11, activa || cambia ? 0.9 : 0.45,
                color: activa ? (ok ? Tema.Cian : Tema.Rojo) : Tema.Ambar));
        }
        return new Border
        {
            BorderBrush = Tema.Pincel(color, activa ? 0.45 : 0.3),
            BorderThickness = new Thickness(1, 0, 0, 0),
            Background = Tema.Pincel(color, 0.05),
            Padding = new Thickness(10, 6),
            Child = new StackPanel { Children = { cabecera, lista } },
        };
    }

    // --- conversación ---------------------------------------------------------------------------------------
    void Burbuja(string texto, bool mia, bool aviso = false)
    {
        if (string.IsNullOrWhiteSpace(texto)) return;
        var color = mia ? Tema.Cian : aviso ? Tema.Ambar : Color.Parse("#9fb3c8");
        var quien = Tema.Texto(mia ? "TÚ" : "ARIS", 9, 0.6, mono: true, color: color);
        quien.LetterSpacing = 2;
        quien.HorizontalAlignment = mia ? HorizontalAlignment.Right : HorizontalAlignment.Left;
        _charla.Children.Add(new StackPanel
        {
            Spacing = 2,
            HorizontalAlignment = mia ? HorizontalAlignment.Right : HorizontalAlignment.Left,
            Children =
            {
                quien,
                new Border
                {
                    MaxWidth = 290,
                    Padding = new Thickness(10, 7),
                    CornerRadius = new CornerRadius(2),
                    Background = Tema.Pincel(color, mia ? 0.12 : 0.06),
                    BorderBrush = Tema.Pincel(color, mia ? 0.5 : 0.22),
                    BorderThickness = mia ? new Thickness(0, 0, 2, 0) : new Thickness(2, 0, 0, 0),
                    Child = new SelectableTextBlock
                    {
                        Text = texto, TextWrapping = TextWrapping.Wrap, FontSize = 13,
                        Foreground = new SolidColorBrush(Color.Parse(mia ? "#e6fbff" : "#d7e3ee")),
                    },
                },
            },
        });
        while (_charla.Children.Count > 200) _charla.Children.RemoveAt(0);
        Dispatcher.UIThread.Post(_scroll.ScrollToEnd, DispatcherPriority.Background);
    }

    void Pendiente(int id, string descripcion)
    {
        Quitar(id);
        var aprobar = new Button { Content = "Aprobar", FontSize = 11 };
        var rechazar = new Button { Content = "Rechazar", FontSize = 11 };
        aprobar.Click += (_, _) => _motor.Aprobar(id, true);
        rechazar.Click += (_, _) => _motor.Aprobar(id, false);
        var tarjeta = new Border
        {
            Padding = new Thickness(10),
            BorderThickness = new Thickness(1),
            BorderBrush = Tema.Pincel(Tema.Ambar, 0.7),
            Background = Tema.Pincel(Tema.Ambar, 0.08),
            Child = new StackPanel
            {
                Children =
                {
                    Tema.Texto($"PENDIENTE {id}: {descripcion}", 12, 0.95, color: Tema.Ambar),
                    new StackPanel
                    {
                        Orientation = Orientation.Horizontal, Spacing = 8, Margin = new Thickness(0, 6, 0, 0),
                        Children = { aprobar, rechazar },
                    },
                },
            },
        };
        _tarjetas[id] = tarjeta;
        _pendientes.Children.Add(tarjeta);
    }

    void Quitar(int id)
    {
        if (_tarjetas.Remove(id, out var tarjeta)) _pendientes.Children.Remove(tarjeta);
    }
}
