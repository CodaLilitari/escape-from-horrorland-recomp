// SPDX-License-Identifier: MIT
// All poster art is drawn here. The launcher never needs a game's assets to open.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Runtime.InteropServices;

namespace Recomp {
    static class Theme {
        public const string Name = "Escape from HorrorLand", Check = "Checks both CDs and the video driver", Year = "1996";
        public static readonly Color Accent = Art.C(0xb0f65e), Surface = Art.C(0x101d24),
            Edge = Art.C(0x4f6e72), Type = Art.C(0xfff9eb), Sub = Art.C(0xb4cdd4);
    }

    static class Art {
        public const int W = 880, H = 234;
        public static Color C(int rgb) { return Color.FromArgb(unchecked((int)0xff000000) | rgb); }
        static Color A(int opacity, int rgb) { return Color.FromArgb(opacity, C(rgb)); }
        static Brush Fade(int y, int height, int from, int to) {
            return new LinearGradientBrush(new Rectangle(0,y,W,height),C(from),C(to),90f);
        }
        static void Line(Graphics g, Color c, float w, float x, float y, float a, float b) {
            using (Pen pen = new Pen(c, w)) g.DrawLine(pen,x,y,a,b);
        }
        static void Rect(Graphics g, Color c, float x, float y, float w, float h) {
            using (Brush b = new SolidBrush(c)) g.FillRectangle(b,x,y,w,h);
        }
        static void Disk(Graphics g, Color c, float x, float y, float w, float h) {
            using (Brush b = new SolidBrush(c)) g.FillEllipse(b,x,y,w,h);
        }
        static PointF[] Points(float[] xy) {
            PointF[] p = new PointF[xy.Length/2];
            for (int i=0; i<p.Length; ++i) p[i]=new PointF(xy[i*2],xy[i*2+1]);
            return p;
        }
        static void Poly(Graphics g, Color c, params float[] xy) {
            using (Brush b = new SolidBrush(c)) g.FillPolygon(b,Points(xy));
        }
        static void TextMark(Graphics g, string text, RectangleF box, string face,
                             int top, int bottom, float stroke, int ink, float slant) {
            using (Font f = new Font(face,72,FontStyle.Regular,GraphicsUnit.Pixel))
            using (GraphicsPath p = new GraphicsPath()) {
                p.AddString(text,f.FontFamily,0,f.Size,PointF.Empty,StringFormat.GenericTypographic);
                RectangleF r=p.GetBounds();
                float sx=box.Width/r.Width, sy=box.Height/r.Height;
                using (Matrix m=new Matrix(sx,0,-slant*sy,sy,box.X-sx*r.X+slant*sy*r.Bottom,box.Y-sy*r.Y))
                    p.Transform(m);
                using (Pen pen=new Pen(C(ink),stroke))
                using (Brush fill=new LinearGradientBrush(box,C(top),C(bottom),90f)) {
                    pen.LineJoin=LineJoin.Round;
                    if (stroke>0) {
                        GraphicsState offset=g.Save();
                        g.TranslateTransform(2,4);
                        g.DrawPath(pen,p);
                        using (Brush bg=new SolidBrush(C(ink))) g.FillPath(bg,p);
                        g.Restore(offset);
                        g.DrawPath(pen,p);
                    }
                    g.FillPath(fill,p);
                }
            }
        }
        static void Shade(Graphics g, int rgb, int width) {
            using (Brush b=new LinearGradientBrush(new Rectangle(0,0,width,H),A(244,rgb),A(0,rgb),0f))
                g.FillRectangle(b,0,0,width,H);
        }
        static void Grain(Bitmap img) {
            Rectangle r=new Rectangle(0,0,img.Width,img.Height);
            BitmapData data=img.LockBits(r,ImageLockMode.ReadWrite,PixelFormat.Format32bppArgb);
            try {
                byte[] buf=new byte[data.Stride*img.Height];
                Marshal.Copy(data.Scan0,buf,0,buf.Length);
                Random rnd=new Random(83);
                for (int i=0;i<buf.Length;i+=4) {
                    int delta=rnd.Next(-10,11);
                    for (int k=0;k<3;k++) buf[i+k]=(byte)Math.Max(0,Math.Min(255,buf[i+k]+delta));
                }
                Marshal.Copy(buf,0,data.Scan0,buf.Length);
            } finally { img.UnlockBits(data); }
        }

        public static Bitmap Poster() {
            Bitmap image=new Bitmap(W*2,H*2);
            using (Graphics g=Graphics.FromImage(image)) {
                g.ScaleTransform(2,2);
                g.SmoothingMode=SmoothingMode.AntiAlias;
                g.PixelOffsetMode=PixelOffsetMode.HighQuality;
                Paint(g);
            }
            Grain(image);
            return image;
        }
        static void Rail(Graphics g,float start,float end,float y1,float y2,float height) {
            Color shadow=C(0x0b1525);
            float px=start,py=y1;
            for(int i=1;i<=42;i++){
                float p=i/42f;
                float x=start+(end-start)*p,y=y1+(y2-y1)*p-height*(float)Math.Sin(p*Math.PI);
                Line(g,shadow,2,px,py,px,246);
                Line(g,shadow,1,px,py+1,x,y+22);
                if(i%2==0)Line(g,A(100,0x77ded1),1,x+1,y+6,x+1,224);
                Line(g,shadow,5,px,py,x,y);
                Line(g,shadow,2,px,py+8,x,y+8);
                Line(g,C(0xe9b465),1,px,py-2,x,y-2);
                if(i%2==1)Disk(g,C(0xffdf8e),x-1.5f,y-4,3,3);
                px=x;py=y;
            }
        }
        static void Wheel(Graphics g, float cx, float cy,float rad) {
            Color steel=C(0x0b142b);
            for(int i=-1;i<=1;i+=2){
                Line(g,steel,7,cx,cy,cx+i*42,237);
                Line(g,C(0x56948d),1,cx,cy,cx+i*42-2,237);
            }
            for(int i=0;i<20;i++){
                double a=2*Math.PI*i/20;
                float x=cx+rad*(float)Math.Cos(a), y=cy+rad*(float)Math.Sin(a);
                float lx=cx+rad*(float)Math.Cos(a-.31416),ly=cy+rad*(float)Math.Sin(a-.31416);
                Line(g,steel,2.5f,lx,ly,x,y);Line(g,steel,1.5f,x,y,cx,cy);
                Disk(g,A(72,0xffdd79),x-6,y-6,12,12);
                Disk(g,C(0xffe29e),x-1.7f,y-1.7f,3.5f,3.5f);
                if(i%2==0){
                    Line(g,steel,1,x,y,x-6,y+10);Line(g,steel,1,x,y,x+6,y+10);
                    Poly(g,steel,x-8,y+8,x+8,y+8,x+6,y+16,x-6,y+16);
                    Line(g,C(0xbb3a52),2,x-5,y+11,x+5,y+11);
                }
            }
            Disk(g,steel,cx-10,cy-10,20,20); Disk(g,C(0xc38b51),cx-3,cy-3,6,6);
        }
        static void Tower(Graphics g, int x,int y) {
            Color dark=C(0x080f1c);
            Rect(g,dark,x-20,y,40,230);
            Rect(g,C(0x163634),x-17,y+2,10,220);
            Poly(g,dark,x-29,y+2,x-15,y-19,x-8,y-36,x,y-69,x+9,y-36,x+14,y-25,x+28,y+2);
            Poly(g,C(0x523453),x-24,y-1,x-7,y-33,x,y-59,x-12,y-1);
            Line(g,C(0xd7c383),1.5f,x-24,y+1,x+29,y+1);
            Line(g,dark,1.6f,x,y-59,x,y-85);
            Poly(g,C(0xa42c4c),x+1,y-84,x+25,y-80,x+13,y-76,x+20,y-70,x+1,y-73);
            for(int i=0;i<2;i++){
                Disk(g,C(0xffc768),x-11+14*i,y+10,8,11);
                Rect(g,C(0xffc768),x-11+14*i,y+15,8,10);
                Line(g,dark,1,x-7+14*i,y+10,x-7+14*i,y+25);
            }
            for(int i=0;i<3;i++)Rect(g,C(0x274e46),x-20,y+32+i*15,40,2);
        }
        static void Paint(Graphics g) {
            using(Brush sky=Fade(0,H,0x152341,0x58bb9d))g.FillRectangle(sky,0,0,W,H);
            Random rng=new Random(164);
            for(int k=0;k<186;k++){
                int r=rng.Next(1,3);
                Disk(g,A(rng.Next(59,227),0xdef7e9),rng.Next(0,881),rng.Next(0,162),r,r);
            }
            for(int i=0;i<14;i++)Disk(g,A(16,0xe0f9af),550+i*3,-19+i*3,192-i*6,192-i*6);
            Disk(g,C(0xe6f4b9),591,22,111,110);
            Disk(g,C(0xfafbcf),600,29,97,94);
            for(int i=0;i<27;i++){
                int x=rng.Next(460,887), y=rng.Next(29,168);
                Disk(g,A(71,0x407787),x,y,rng.Next(92,216),rng.Next(3,15));
            }
            for(int i=0;i<6;i++){
                GraphicsState bat=g.Save();
                g.TranslateTransform(540+i*47,56-(i%3)*12);
                g.RotateTransform(i%2==0?-20:14);
                float scale=.72f+(i%3)*.21f;
                g.ScaleTransform(scale,scale);
                Poly(g,C(0x0b1426),-13,-5,-8,-6,-3,-3,0,0,3,-3,8,-6,13,-5,9,-2,8,1,4,1,0,5,-4,1,-8,1,-9,-2);
                g.Restore(bat);
            }
            for(int i=0;i<68;i++){
                float x=300+rng.Next(600),y=122+rng.Next(90);
                Poly(g,C(0x194644),x,y-33,x+16,y+8,x+7,y+8,x+21,y+29,x+12,y+29,x+27,250,x-28,250,x-10,y+29,x-19,y+29,x-6,y+8,x-16,y+8);
            }
            Wheel(g,780,110,72);
            Rail(g,310,608,218,217,127);
            Rail(g,577,893,240,185,36);
            Color shadow=C(0x08121c);
            Poly(g,shadow,0,242,0,190,272,181,462,161,563,196,712,192,857,164,890,179,890,245);
            {
                int x=826;
                Poly(g,shadow,x-51,204,x-17,172,x,142,x+18,173,x+51,204);
                Poly(g,C(0x872343),x-33,189,x-9,171,x,148,x-1,173,x+9,189);
                Line(g,C(0xe2a649),1,x,143,x,129);
                Poly(g,C(0xea5538),x,127,x+15,131,x,135);
                for(int i=-1;i<=1;i++) Rect(g,C(0xf3c565),x+i*15-6,195,11,11);
            }
            Disk(g,shadow,548,87,197,177);
            Rect(g,shadow,546,166,200,77);
            Disk(g,C(0x31766e),571,126,151,151);
            Disk(g,C(0x143743),576,130,141,135);
            for(int i=0;i<22;i++){
                double a=i*Math.PI/21;
                Disk(g,C(i%2==0?0xe5fa74:0xf09546),643+(float)Math.Cos(a)*95,175-(float)Math.Sin(a)*86,4,4);
            }
            for(int i=0;i<15;i++){
                float x=583+i*9.0f;
                float top=157+Math.Abs(i-7)*5;
                if (i>=6 && i<=8)continue;
                Line(g,shadow,3,x,top,x,231);
                Poly(g,shadow,x,top-10,x-4,top+5,x+4,top+5);
            }
            Tower(g,551,138);Tower(g,742,138);
            Poly(g,C(0x050c14),588,232,641,183,654,183,704,232);
            Poly(g,C(0x62836b),601,234,644,184,650,184,693,234);
            for(int j=0;j<6;j++)Line(g,shadow,1.4f,631-8*j,194+7*j,662+8*j,194+7*j);
            for(int j=0;j<13;j++){
                int x=rng.Next(420,820), y=rng.Next(214,241);
                Disk(g,A(46,0x9cdda8),x,y,180,14);
            }
            Shade(g,0x09132a,546);
            TextMark(g,"G O O S E B U M P S",new RectangleF(44,31,223,17),"Arial Black",0xffec91,0xe4a735,2,0x0c1928,.01f);
            Line(g,C(0xeecd77),1.8f,285,39,421,39);
            Disk(g,C(0xeecd77),422,36,6,6);
            TextMark(g,"ESCAPE FROM",new RectangleF(43,65,382,41),"Georgia",0xfff7d4,0xecc46a,4,0x0c1834,.03f);
            TextMark(g,"HORRORLAND",new RectangleF(33,120,470,77),"Impact",0xebff88,0x82dd60,6,0x0b1725,.024f);
            int[] stains={52,92,137,183,253,310,401,444};
            for(int i=0;i<stains.Length;i++){
                int x=stains[i], y=204+(i%3)*5;
                Line(g,C(0x86dd60),2,x,197,x,y);Disk(g,C(0x86dd60),x-2,y-1,4,6);
            }
        }
    }
}
