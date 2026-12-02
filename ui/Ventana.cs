using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Controls.Shapes;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;

namespace Aris;

public sealed class Ventana : Window
{
    static readonly Dictionary<string, (Color color, double ritmo, string texto)> Estados = new()
    {
        ["desconectada"] = (Color.Parse("#6b7280"), 0.0, "Arrancando…"),
        ["reposo"] = (Color.Parse("#38a3ff"), 0.6, "En reposo"),
        ["escuchando"] = (Color.Parse("#2fe0a2"), 1.6, "Te escucho"),
        ["pensando"] = (Color.Parse("#ffc145"), 3.0, "Pensando"),
        ["hablando"] = (Color.Parse("#b48cff"), 2.2, "Hablando"),
    };

    readonly Motor _motor = new();
    readonly Ellipse _orbe = new() { Width = 96, Height = 96 };
    readonly Ellipse _halo = new() { Width = 132, Height = 132, Opacity = 0.25 };
    readonly TextBlock _estadoTexto = new()
    {
        HorizontalAlignment = HorizontalAlignment.Center, Foreground = Brushes.Gray, FontSize = 13,
    };
    readonly StackPanel _charla = new() { Spacing = 6, Margin = new Thickness(12, 4) };
    readonly StackPanel _pendientes = new() { Spacing = 6, Margin = new Thickness(12, 0, 12, 6) };
    readonly Dictionary<int, Control> _tarjetas = new();
    readonly ScrollViewer _scroll = new();
    readonly TextBox _entrada = new() { Watermark = "Escribe una orden o di «ARIS»…" };
    readonly ToggleButton _mic = new() { Content = "Micrófono", IsChecked = false, IsEnabled = false };
    readonly DispatcherTimer _pulso = new() { Interval = TimeSpan.FromMilliseconds(50) };
    readonly DispatcherTimer _finHabla = new();
    string _estado = "desconectada";
    double _fase;

    public Ventana()
    {
        Title = "A.R.I.S";
        Width = 420;
        Height = 660;
        MinWidth = 340;
        MinHeight = 420;
        Background = new SolidColorBrush(Color.Parse("#0d1117"));

        var cabecera = new Grid { Height = 150 };
        cabecera.Children.Add(_halo);
        cabecera.Children.Add(_orbe);
        foreach (var e in new[] { _halo, _orbe })
        {
            e.HorizontalAlignment = HorizontalAlignment.Center;
            e.VerticalAlignment = VerticalAlignment.Center;
            e.RenderTransformOrigin = RelativePoint.Center;
        }

        _scroll.Content = _charla;
        var pie = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto"), Margin = new Thickness(12) };
        pie.Children.Add(_entrada);
        Grid.SetColumn(_mic, 1);
        _mic.Margin = new Thickness(8, 0, 0, 0);
        pie.Children.Add(_mic);

        var raiz = new Grid { RowDefinitions = new RowDefinitions("Auto,Auto,*,Auto,Auto") };
        Control[] filas = { cabecera, _estadoTexto, _scroll, _pendientes, pie };
        for (var i = 0; i < filas.Length; i++)
        {
            Grid.SetRow(filas[i], i);
            raiz.Children.Add(filas[i]);
        }
        Content = raiz;

        _entrada.KeyDown += (_, e) =>
        {
            if (e.Key != Key.Enter || string.IsNullOrWhiteSpace(_entrada.Text)) return;
            var texto = _entrada.Text.Trim();
            _entrada.Text = "";
            Burbuja(texto, mia: true);
            _motor.Decir(texto);
        };
        _mic.IsCheckedChanged += (_, _) =>
        {
            var error = _motor.Microfono(_mic.IsChecked == true);
            if (error != null) Burbuja(error, mia: false);
        };
        _pulso.Tick += (_, _) => Latir();
        _pulso.Start();
        _finHabla.Tick += (_, _) =>
        {
            _finHabla.Stop();
            if (_estado == "hablando") Estado("reposo");
        };

        _motor.Mensaje += m => Dispatcher.UIThread.Post(() => Recibir(m));
        _motor.Conexion += ok => Dispatcher.UIThread.Post(() =>
        {
            Estado(ok ? "reposo" : "desconectada");
            // No se cierra nada: el núcleo se está actualizando (o se cayó y se vuelve a lanzar solo).
            if (!ok) _estadoTexto.Text = "Actualizándome… vuelvo en unos segundos";
        });
        Estado("desconectada");
        Opened += async (_, _) =>
        {
            var error = await _motor.IniciarAsync();
            if (error != null)
            {
                _estadoTexto.Text = "No pude arrancar";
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

    void Recibir(JsonNode m)
    {
        var datos = m["datos"];
        var texto = datos?["texto"]?.GetValue<string>() ?? "";
        switch (m["tipo"]!.GetValue<string>())
        {
            case "decir":
                Burbuja(texto, mia: false);
                Estado("hablando");
                _finHabla.Stop();
                var hablado = datos?["voz"]?.GetValue<string>() ?? texto;
                _finHabla.Interval = TimeSpan.FromSeconds(1 + hablado.Length / 13.0);
                _finHabla.Start();
                break;
            case "texto_oido":
                Burbuja(texto, mia: true);
                break;
            case "estado":
                var e = datos?["estado"]?.GetValue<string>() ?? "reposo";
                if (!(e == "reposo" && _estado == "hablando")) Estado(e);
                break;
            case "aviso":
                Burbuja("Aviso: " + texto, mia: false);
                break;
            case "error":
                Burbuja("Error: " + texto, mia: false);
                break;
            case "pedir_aprobacion":
                Pendiente(datos!["pendiente"]!.GetValue<int>(),
                    datos["descripcion"]?.GetValue<string>() ?? "");
                break;
            case "pendiente_cerrado":
                Quitar(datos!["pendiente"]!.GetValue<int>());
                break;
        }
    }

    void Estado(string estado)
    {
        if (!Estados.TryGetValue(estado, out var e)) return;
        _estado = estado;
        _estadoTexto.Text = e.texto;
        _orbe.Fill = new RadialGradientBrush
        {
            GradientStops =
            {
                new GradientStop(Colors.White, 0),
                new GradientStop(e.color, 0.45),
                new GradientStop(Color.FromArgb(0, e.color.R, e.color.G, e.color.B), 1),
            },
        };
        _halo.Fill = new SolidColorBrush(e.color);
    }

    void Latir()
    {
        var ritmo = Estados[_estado].ritmo;
        if (ritmo == 0) return;
        _fase += 0.05 * ritmo * 2 * Math.PI / 2;
        var s = Math.Sin(_fase);
        _orbe.RenderTransform = new ScaleTransform(1 + 0.05 * s, 1 + 0.05 * s);
        _halo.RenderTransform = new ScaleTransform(1 + 0.12 * s, 1 + 0.12 * s);
        _halo.Opacity = 0.16 + 0.10 * (s + 1) / 2;
    }

    void Burbuja(string texto, bool mia)
    {
        if (string.IsNullOrWhiteSpace(texto)) return;
        _charla.Children.Add(new Border
        {
            CornerRadius = new CornerRadius(10),
            Padding = new Thickness(10, 6),
            MaxWidth = 320,
            HorizontalAlignment = mia ? HorizontalAlignment.Right : HorizontalAlignment.Left,
            Background = new SolidColorBrush(Color.Parse(mia ? "#1f6feb" : "#21262d")),
            Child = new SelectableTextBlock
            {
                Text = texto, TextWrapping = TextWrapping.Wrap, Foreground = Brushes.White,
            },
        });
        while (_charla.Children.Count > 200) _charla.Children.RemoveAt(0);
        Dispatcher.UIThread.Post(_scroll.ScrollToEnd, DispatcherPriority.Background);
    }

    void Pendiente(int id, string descripcion)
    {
        Quitar(id);
        var aprobar = new Button { Content = "Aprobar" };
        var rechazar = new Button { Content = "Rechazar" };
        aprobar.Click += (_, _) => _motor.Aprobar(id, true);
        rechazar.Click += (_, _) => _motor.Aprobar(id, false);
        var botones = new StackPanel
        {
            Orientation = Orientation.Horizontal, Spacing = 8, Margin = new Thickness(0, 6, 0, 0),
            Children = { aprobar, rechazar },
        };
        var tarjeta = new Border
        {
            CornerRadius = new CornerRadius(8),
            Padding = new Thickness(10),
            BorderThickness = new Thickness(1),
            BorderBrush = new SolidColorBrush(Color.Parse("#d29922")),
            Background = new SolidColorBrush(Color.Parse("#2b2111")),
            Child = new StackPanel
            {
                Children =
                {
                    new TextBlock
                    {
                        Text = $"Pendiente {id}: {descripcion}", TextWrapping = TextWrapping.Wrap,
                        Foreground = Brushes.White,
                    },
                    botones,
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
