using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;

namespace Aris;

/// <summary>Colores y letras de la interfaz (estilo HUD).</summary>
public static class Tema
{
    public static readonly Color Cian = Color.Parse("#2bd9ff");
    public static readonly Color Ambar = Color.Parse("#ffc145");
    public static readonly Color Rojo = Color.Parse("#ff5d6c");
    public static readonly Color Verde = Color.Parse("#2fe0a2");
    public static readonly Color Fondo = Color.Parse("#03070d");
    public static readonly Color Panel = Color.Parse("#c00a1622");
    public static readonly FontFamily Mono = new("DejaVu Sans Mono, Noto Sans Mono, monospace");

    public static IBrush Pincel(Color c, double a = 1) =>
        new SolidColorBrush(Color.FromArgb((byte)(c.A * a), c.R, c.G, c.B));

    public static Color PorCarga(double v) => v >= 0.9 ? Rojo : v >= 0.75 ? Ambar : Cian;

    public static TextBlock Texto(string t, double tam = 12, double alfa = 0.85, bool mono = false, Color? color = null) => new()
    {
        Text = t,
        FontSize = tam,
        Foreground = Pincel(color ?? Cian, alfa),
        FontFamily = mono ? Mono : FontFamily.Default,
        TextWrapping = TextWrapping.Wrap,
    };
}

/// <summary>Un panel con borde fino y esquinas marcadas, y su título en mayúsculas.</summary>
public sealed class Marco : Decorator
{
    public Marco(string titulo, Control contenido, string? derecha = null)
    {
        var cabecera = new Grid { ColumnDefinitions = new ColumnDefinitions("Auto,*,Auto"), Margin = new Thickness(0, 0, 0, 8) };
        cabecera.Children.Add(new Border
        {
            Width = 3, Height = 12, Background = Tema.Pincel(Tema.Cian), Margin = new Thickness(0, 0, 7, 0),
            VerticalAlignment = VerticalAlignment.Center,
        });
        var t = Tema.Texto(titulo.ToUpperInvariant(), 11, 0.95, mono: true);
        t.LetterSpacing = 2;
        Grid.SetColumn(t, 1);
        cabecera.Children.Add(t);
        if (derecha != null)
        {
            Derecha.Text = derecha;
            Grid.SetColumn(Derecha, 2);
            cabecera.Children.Add(Derecha);
        }
        Child = new DockPanel { Children = { cabecera, contenido } };
        DockPanel.SetDock(cabecera, Dock.Top);
        Padding = new Thickness(12, 10, 12, 12);
        Margin = new Thickness(0, 0, 0, 10);
    }

    public TextBlock Derecha { get; } = Tema.Texto("", 10, 0.55, mono: true);

    public override void Render(DrawingContext g)
    {
        var r = new Rect(Bounds.Size).Deflate(0.5);
        g.DrawRectangle(new SolidColorBrush(Tema.Panel), new Pen(Tema.Pincel(Tema.Cian, 0.18), 1), r);
        var esquina = new Pen(Tema.Pincel(Tema.Cian, 0.8), 1.6);
        const double l = 10;
        g.DrawLine(esquina, r.TopLeft, r.TopLeft + new Point(l, 0));
        g.DrawLine(esquina, r.TopLeft, r.TopLeft + new Point(0, l));
        g.DrawLine(esquina, r.TopRight, r.TopRight + new Point(-l, 0));
        g.DrawLine(esquina, r.TopRight, r.TopRight + new Point(0, l));
        g.DrawLine(esquina, r.BottomLeft, r.BottomLeft + new Point(l, 0));
        g.DrawLine(esquina, r.BottomLeft, r.BottomLeft + new Point(0, -l));
        g.DrawLine(esquina, r.BottomRight, r.BottomRight + new Point(-l, 0));
        g.DrawLine(esquina, r.BottomRight, r.BottomRight + new Point(0, -l));
    }
}

/// <summary>Barra segmentada: etiqueta a la izquierda, valor a la derecha y la barra debajo.</summary>
public sealed class Barra : StackPanel
{
    readonly TextBlock _etiqueta, _valor;
    readonly Segmentos _barra = new();

    public Barra(string etiqueta)
    {
        Spacing = 3;
        Margin = new Thickness(0, 0, 0, 8);
        _etiqueta = Tema.Texto(etiqueta, 11, 0.75, mono: true);
        _valor = Tema.Texto("—", 11, 0.95, mono: true);
        _valor.HorizontalAlignment = HorizontalAlignment.Right;
        var fila = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto") };
        fila.Children.Add(_etiqueta);
        Grid.SetColumn(_valor, 1);
        fila.Children.Add(_valor);
        Children.Add(fila);
        Children.Add(_barra);
    }

    public void Poner(double valor, string texto, string? etiqueta = null)
    {
        _barra.Valor = Math.Clamp(valor, 0, 1);
        _valor.Text = texto;
        _valor.Foreground = Tema.Pincel(Tema.PorCarga(valor), 0.95);
        if (etiqueta != null) _etiqueta.Text = etiqueta;
        _barra.InvalidateVisual();
    }

    sealed class Segmentos : Control
    {
        public double Valor;
        public Segmentos() { Height = 7; }

        public override void Render(DrawingContext g)
        {
            const int n = 32;
            var w = Bounds.Width;
            var paso = w / n;
            var color = Tema.PorCarga(Valor);
            var llenos = Valor * n;
            for (var i = 0; i < n; i++)
            {
                var a = i + 1 <= llenos ? 0.9 : i < llenos ? 0.9 * (llenos - i) : 0.12;
                g.FillRectangle(Tema.Pincel(i < llenos ? color : Tema.Cian, Math.Max(a, 0.12)),
                    new Rect(i * paso, 0, Math.Max(1, paso - 2), Bounds.Height));
            }
        }
    }
}

/// <summary>Gráfica de línea de los últimos valores (0..1), como un osciloscopio.</summary>
public sealed class Grafica : Control
{
    readonly Queue<double> _valores = new();
    const int Max = 60;

    public Grafica() { Height = 30; Margin = new Thickness(0, 0, 0, 8); }

    public void Anadir(double v)
    {
        _valores.Enqueue(Math.Clamp(v, 0, 1));
        while (_valores.Count > Max) _valores.Dequeue();
        InvalidateVisual();
    }

    public override void Render(DrawingContext g)
    {
        var w = Bounds.Width;
        var h = Bounds.Height;
        var rejilla = new Pen(Tema.Pincel(Tema.Cian, 0.08), 1);
        for (var i = 1; i < 4; i++) g.DrawLine(rejilla, new Point(0, h * i / 4), new Point(w, h * i / 4));
        for (var i = 1; i < 10; i++) g.DrawLine(rejilla, new Point(w * i / 10, 0), new Point(w * i / 10, h));
        var v = _valores.ToArray();
        if (v.Length < 2) return;
        var paso = w / (Max - 1);
        var x0 = w - (v.Length - 1) * paso;
        var linea = new StreamGeometry();
        var area = new StreamGeometry();
        using (var l = linea.Open())
        using (var a = area.Open())
        {
            a.BeginFigure(new Point(x0, h), true);
            for (var i = 0; i < v.Length; i++)
            {
                var p = new Point(x0 + i * paso, h - v[i] * (h - 2) - 1);
                if (i == 0) l.BeginFigure(p, false);
                else l.LineTo(p);
                a.LineTo(p);
            }
            a.LineTo(new Point(w, h));
            a.EndFigure(true);
            l.EndFigure(false);
        }
        g.DrawGeometry(Tema.Pincel(Tema.Cian, 0.12), null, area);
        g.DrawGeometry(null, new Pen(Tema.Pincel(Tema.Cian, 0.9), 1.3), linea);
    }
}
