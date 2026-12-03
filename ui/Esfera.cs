using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Threading;

namespace Aris;

/// <summary>La esfera de ARIS: de cristal (transparente, con malla y brillo en el borde), con anillos de HUD y
/// partículas. En reposo las partículas la rodean en órbitas tranquilas; cuando habla se agitan, se separan y
/// laten; cuando escucha se recogen hacia ella; cuando piensa giran deprisa.</summary>
public sealed class Esfera : Control
{
    sealed class Particula
    {
        public double Radio, Inclinacion, Nodo, Fase, Velocidad, Tamano, Semilla;
    }

    readonly Particula[] _particulas;
    readonly DispatcherTimer _reloj = new() { Interval = TimeSpan.FromMilliseconds(33) };
    readonly DateTime _inicio = DateTime.UtcNow;
    double _t, _antes, _giro, _energia;
    Color _color = Color.Parse("#2bd9ff"), _colorObjetivo = Color.Parse("#2bd9ff");
    double _velocidad = 1, _velocidadObjetivo = 1, _recogida = 1, _recogidaObjetivo = 1;
    string _estado = "reposo";
    string _rotulo = "En reposo";

    static readonly Typeface Letra = new("DejaVu Sans Mono, Noto Sans Mono, monospace", FontStyle.Normal, FontWeight.Light);
    static readonly Typeface LetraTitulo = new("DejaVu Sans, Noto Sans, sans-serif", FontStyle.Normal, FontWeight.Light);

    public Esfera()
    {
        var azar = new Random(7);
        _particulas = Enumerable.Range(0, 160).Select(_ => new Particula
        {
            Radio = 1.14 + Math.Pow(azar.NextDouble(), 1.6) * 0.5,
            Inclinacion = (azar.NextDouble() - 0.5) * 1.4,
            Nodo = azar.NextDouble() * Math.PI * 2,
            Fase = azar.NextDouble() * Math.PI * 2,
            Velocidad = (0.18 + azar.NextDouble() * 0.35) * (azar.NextDouble() < 0.2 ? -1 : 1),
            Tamano = 1.2 + azar.NextDouble() * 2.0,
            Semilla = azar.NextDouble() * 100,
        }).ToArray();
        _reloj.Tick += (_, _) => Paso();
        AttachedToVisualTree += (_, _) => _reloj.Start();
        DetachedFromVisualTree += (_, _) => _reloj.Stop();
    }

    /// <summary>reposo | escuchando | pensando | hablando | desconectada</summary>
    public void Estado(string estado, string rotulo)
    {
        _estado = estado;
        _rotulo = rotulo;
        // El PC es un i5 de 2011: en reposo bastan 15 fotogramas por segundo; al hablar o pensar, 30.
        _reloj.Interval = TimeSpan.FromMilliseconds(estado is "hablando" or "pensando" or "escuchando" ? 33 : 66);
        (_colorObjetivo, _velocidadObjetivo, _recogidaObjetivo) = estado switch
        {
            "escuchando" => (Color.Parse("#2fe0a2"), 0.8, 0.86),
            "pensando" => (Color.Parse("#ffc145"), 3.2, 0.95),
            "hablando" => (Color.Parse("#46e6ff"), 2.0, 1.0),
            "desconectada" => (Color.Parse("#5b6676"), 0.25, 1.05),
            _ => (Color.Parse("#2bd9ff"), 1.0, 1.0),
        };
    }

    void Paso()
    {
        _t = (DateTime.UtcNow - _inicio).TotalSeconds;
        var dt = Math.Clamp(_t - _antes, 0, 0.1);
        _antes = _t;
        // Sin acceso al audio: la «voz» se imita con dos ondas que no se repiten igual (sílabas y frases).
        var objetivo = _estado == "hablando"
            ? 0.45 + 0.55 * Math.Abs(Math.Sin(_t * 7.3) * Math.Sin(_t * 2.9 + 1.3))
            : _estado == "pensando" ? 0.18 : 0;
        _energia += (objetivo - _energia) * (objetivo > _energia ? 0.35 : 0.08);
        _velocidad += (_velocidadObjetivo - _velocidad) * 0.05;
        _recogida += (_recogidaObjetivo - _recogida) * 0.06;
        _color = Mezclar(_color, _colorObjetivo, 0.07);
        _giro += dt * 0.25 * _velocidad;
        foreach (var p in _particulas)
            p.Fase += dt * p.Velocidad * _velocidad * (1 + 1.5 * _energia);
        InvalidateVisual();
    }

    static Color Mezclar(Color a, Color b, double k) => Color.FromArgb(
        (byte)(a.A + (b.A - a.A) * k), (byte)(a.R + (b.R - a.R) * k),
        (byte)(a.G + (b.G - a.G) * k), (byte)(a.B + (b.B - a.B) * k));

    Color Alfa(double a) => Color.FromArgb((byte)Math.Clamp(a * 255, 0, 255), _color.R, _color.G, _color.B);

    // Cada fotograma pide cientos de pinceles: se guardan (alfa en 64 pasos) y se tiran solo si cambia el color.
    readonly Dictionary<int, IBrush> _pinceles = new();
    readonly Dictionary<string, FormattedText> _textos = new();
    Color _colorCache;

    IBrush Pincel(double a)
    {
        if (_colorCache != _color)
        {
            _pinceles.Clear();
            _colorCache = _color;
        }
        var k = (int)Math.Round(Math.Clamp(a, 0, 1) * 63);
        if (!_pinceles.TryGetValue(k, out var p))
            _pinceles[k] = p = new Avalonia.Media.Immutable.ImmutableSolidColorBrush(Alfa(k / 63.0));
        return p;
    }

    public override void Render(DrawingContext g)
    {
        var w = Bounds.Width;
        var h = Bounds.Height;
        if (w < 50 || h < 50) return;
        var c = new Point(w / 2, h * 0.47);
        var r = Math.Min(w, h) * 0.24 * (1 + 0.035 * _energia);

        // Resplandor de fondo
        g.DrawEllipse(new RadialGradientBrush
        {
            GradientStops =
            {
                new GradientStop(Alfa(0.09 + 0.10 * _energia), 0),
                new GradientStop(Alfa(0.03), 0.55),
                new GradientStop(Alfa(0), 1),
            },
        }, null, c, r * 2.3, r * 2.3);

        Anillos(g, c, r);

        // Partículas de detrás (se ven a través del cristal)
        var puntos = _particulas.Select(p => Proyectar(p, c, r)).ToArray();
        foreach (var (pt, z, tam, a) in puntos.Where(x => x.z < 0))
            g.DrawEllipse(Pincel(a * 0.45), null, pt, tam, tam);

        Cristal(g, c, r);

        foreach (var (pt, z, tam, a) in puntos.Where(x => x.z >= 0))
        {
            if (tam > 1.4) g.DrawEllipse(Pincel(a * 0.22), null, pt, tam * 2.8, tam * 2.8);   // halo
            g.DrawEllipse(Pincel(a), null, pt, tam, tam);
        }

        Textos(g, c, r, w, h);
    }

    (Point pt, double z, double tam, double a) Proyectar(Particula p, Point c, double r)
    {
        // Agitación al hablar: cada partícula se separa con su propio ritmo
        var agitar = 1 + _energia * 0.32 * Math.Sin(p.Fase * 3 + _t * 6 + p.Semilla);
        var radio = r * p.Radio * _recogida * agitar;
        var x = radio * Math.Cos(p.Fase);
        var y = 0.0;
        var z = radio * Math.Sin(p.Fase);
        // Inclinar la órbita (eje X) y girarla (eje Y)
        var ci = Math.Cos(p.Inclinacion);
        var si = Math.Sin(p.Inclinacion);
        (y, z) = (y * ci - z * si, y * si + z * ci);
        var nodo = p.Nodo + _giro * 0.4;
        var cn = Math.Cos(nodo);
        var sn = Math.Sin(nodo);
        (x, z) = (x * cn + z * sn, -x * sn + z * cn);
        // Un poco de inclinación general, como si la viéramos desde arriba
        const double vista = 0.32;
        (y, z) = (y * Math.Cos(vista) - z * Math.Sin(vista), y * Math.Sin(vista) + z * Math.Cos(vista));
        var escala = 1 / (1 - z / (r * 7));
        var profundidad = (z / (r * 1.8) + 1) / 2;                       // 0 detrás, 1 delante
        var tam = p.Tamano * escala * (1 + 0.6 * _energia) * (Math.Min(r, 260) / 200);
        var a = (0.5 + 0.5 * profundidad) * (0.75 + 0.25 * Math.Sin(_t * 2 + p.Semilla));
        return (new Point(c.X + x * escala, c.Y + y * escala), z, tam, Math.Clamp(a, 0.05, 1));
    }

    void Cristal(DrawingContext g, Point c, double r)
    {
        // Cuerpo: casi transparente en el centro y más luminoso en el borde (como el cristal)
        g.DrawEllipse(new RadialGradientBrush
        {
            GradientOrigin = new RelativePoint(0.38, 0.32, RelativeUnit.Relative),
            GradientStops =
            {
                new GradientStop(Alfa(0.035), 0),
                new GradientStop(Alfa(0.01), 0.6),
                new GradientStop(Alfa(0.09), 0.88),
                new GradientStop(Alfa(0.34), 1),
            },
        }, new Pen(Pincel(0.75), 1.4), c, r, r);

        // Malla: paralelos y meridianos que giran despacio
        var malla = new Pen(Pincel(0.16), 1);
        for (var i = -2; i <= 2; i++)
        {
            var lat = i * Math.PI / 7;
            var rx = r * Math.Cos(lat);
            g.DrawEllipse(null, malla, new Point(c.X, c.Y + r * Math.Sin(lat) * 0.95), rx, rx * 0.22);
        }
        for (var i = 0; i < 6; i++)
        {
            var fi = _giro + i * Math.PI / 6;
            g.DrawEllipse(null, malla, c, Math.Abs(r * Math.Cos(fi)), r);
        }

        // Núcleo: late con la voz
        var nucleo = r * (0.13 + 0.12 * _energia + 0.015 * Math.Sin(_t * 2.2));
        g.DrawEllipse(new RadialGradientBrush
        {
            GradientStops =
            {
                new GradientStop(Color.FromArgb(230, 255, 255, 255), 0),
                new GradientStop(Alfa(0.55 + 0.35 * _energia), 0.35),
                new GradientStop(Alfa(0), 1),
            },
        }, null, c, nucleo * 2.2, nucleo * 2.2);

        // Brillo del cristal
        g.DrawEllipse(new RadialGradientBrush
        {
            GradientStops = { new GradientStop(Color.FromArgb(60, 255, 255, 255), 0), new GradientStop(Color.FromArgb(0, 255, 255, 255), 1) },
        }, null, new Point(c.X - r * 0.36, c.Y - r * 0.46), r * 0.34, r * 0.16);
    }

    void Anillos(DrawingContext g, Point c, double r)
    {
        // Marcas alrededor, como una esfera de reloj
        var marcas = new Pen(Pincel(0.28), 1);
        var largas = new Pen(Pincel(0.55), 1.4);
        var rm = r * 1.95;
        for (var i = 0; i < 90; i++)
        {
            var a = i * Math.PI * 2 / 90 - _giro * 0.15;
            var larga = i % 15 == 0;
            var l = larga ? r * 0.1 : r * 0.04;
            g.DrawLine(larga ? largas : marcas, Polar(c, rm, a), Polar(c, rm - l, a));
        }
        Arcos(g, c, r * 1.72, _giro * 0.9, new[] { (0.0, 0.9), (1.4, 0.5), (2.6, 1.3), (4.6, 0.7) }, 0.45, 2);
        Arcos(g, c, r * 1.82, -_giro * 0.6, new[] { (0.3, 0.25), (1.2, 0.25), (3.3, 1.6), (5.4, 0.3) }, 0.3, 1);
        // Anillo que crece con la voz
        if (_energia > 0.02)
            g.DrawEllipse(null, new Pen(Pincel(0.35 * _energia), 1.2), c, r * (1.15 + 0.35 * _energia), r * (1.15 + 0.35 * _energia));
    }

    void Arcos(DrawingContext g, Point c, double radio, double giro, (double inicio, double largo)[] tramos, double alfa, double grosor)
    {
        var pen = new Pen(Pincel(alfa), grosor, lineCap: PenLineCap.Round);
        foreach (var (inicio, largo) in tramos)
        {
            var a0 = inicio + giro;
            var geo = new StreamGeometry();
            using (var ctx = geo.Open())
            {
                ctx.BeginFigure(Polar(c, radio, a0), false);
                ctx.ArcTo(Polar(c, radio, a0 + largo), new Size(radio, radio), 0, largo > Math.PI, SweepDirection.Clockwise);
                ctx.EndFigure(false);
            }
            g.DrawGeometry(null, pen, geo);
        }
    }

    // Sin datos de idiomas en el binario (InvariantGlobalization): los nombres, a mano.
    static readonly string[] Dias = { "DOMINGO", "LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO" };
    static readonly string[] Meses = { "ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO",
        "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE" };

    static Point Polar(Point c, double r, double a) => new(c.X + r * Math.Cos(a), c.Y + r * Math.Sin(a));

    void Textos(DrawingContext g, Point c, double r, double w, double h)
    {
        var ahora = DateTime.Now;
        Texto(g, ahora.ToString("HH:mm:ss"), new Point(w / 2, 18), 22, Pincel(0.9), Letra, true);
        Texto(g, $"{Dias[(int)ahora.DayOfWeek]} {ahora.Day} DE {Meses[ahora.Month - 1]} DE {ahora.Year}",
            new Point(w / 2, 48), 11, Pincel(0.5), Letra, true);
        var abajo = Math.Min(h - 70, c.Y + r * 2.05 + 14);
        Texto(g, "A . R . I . S", new Point(c.X, abajo), 26, Pincel(0.95), LetraTitulo, true);
        Texto(g, _rotulo.ToUpperInvariant(), new Point(c.X, abajo + 38), 12, Pincel(0.6), Letra, true);
    }

    void Texto(DrawingContext g, string texto, Point centro, double tam, IBrush pincel, Typeface letra, bool centrado)
    {
        // Maquetar texto es caro: solo cuando cambia (el reloj, una vez por segundo)
        var clave = $"{texto}|{tam}|{pincel.GetHashCode()}";
        if (!_textos.TryGetValue(clave, out var ft))
        {
            if (_textos.Count > 64) _textos.Clear();
            _textos[clave] = ft = new FormattedText(texto, CultureInfo.CurrentCulture, FlowDirection.LeftToRight, letra, tam, pincel);
        }
        g.DrawText(ft, centrado ? new Point(centro.X - ft.Width / 2, centro.Y) : centro);
    }
}
