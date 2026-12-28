// Simulated annealing placer for two-sided boards. place.py writes its input and reads its output.
//   java Place.java input.txt output.txt seconds seed
import java.nio.file.*; import java.util.*;

public class Place {
    static int n; static String[] ref; static double[][] cy; static double[][][] pad; static int[][] padNet;   // cy: courtyard
    static double[][][] opp;                                  // what a part blocks on the other side (through-hole pads)
    static int[] sides; static boolean[] fixed; static double[][] reg; static double[] regW;
    static double[] bx;                                       // box around all of a part's shapes, for a quick test
    static double[] x, y; static int[] rot, side;
    static double[][] px, py; static double[][][] shape;      // absolute pads; shapes {side, x1, y1, x2, y2}
    static int nets; static double[] nw; static int[][] netPart, netPad; static double[] netCost;
    static int[][] nearI; static double[] nearW; static int[][] nearOf; static double W, H; static int[][] partNets;
    static final double EDGE = 0.7;

    static double[] tf(double a, double b, int r, int s) {    // KiCad: mirror for the underside, then turn counter-clockwise
        if (s == 1) a = -a;
        switch (r) { case 1: return new double[]{b, -a}; case 2: return new double[]{-a, -b}; case 3: return new double[]{-b, a}; default: return new double[]{a, b}; }
    }
    static double[] rect(double[] c, int i, int s) {
        double[] p = tf(c[0], c[1], rot[i], side[i]), q = tf(c[2], c[3], rot[i], side[i]);
        return new double[]{s, x[i]+Math.min(p[0], q[0]), y[i]+Math.min(p[1], q[1]), x[i]+Math.max(p[0], q[0]), y[i]+Math.max(p[1], q[1])};
    }
    static void refresh(int i) {
        for (int k = 0; k < pad[i].length; k++) { double[] p = tf(pad[i][k][0], pad[i][k][1], rot[i], side[i]); px[i][k] = x[i]+p[0]; py[i][k] = y[i]+p[1]; }
        double[][] s = new double[1+opp[i].length][]; s[0] = rect(cy[i], i, side[i]);
        for (int k = 0; k < opp[i].length; k++) s[k+1] = rect(opp[i][k], i, 1-side[i]);
        shape[i] = s; double a = 1e9, b = 1e9, c = -1e9, d = -1e9;
        for (double[] q : s) { a = Math.min(a, q[1]); b = Math.min(b, q[2]); c = Math.max(c, q[3]); d = Math.max(d, q[4]); }
        bx[4*i] = a; bx[4*i+1] = b; bx[4*i+2] = c; bx[4*i+3] = d;
    }
    static double pair(int i, int j) {
        if (fixed[i] && fixed[j]) return 0;                   // check_fit.py and the rule check judge those
        double c = 0;
        for (double[] a : shape[i]) for (double[] b : shape[j]) if (a[0] == b[0]) {
            double dx = Math.min(a[3], b[3])-Math.max(a[1], b[1]), dy = Math.min(a[4], b[4])-Math.max(a[2], b[2]);
            if (dx > 1e-6 && dy > 1e-6) c += dx*dy+0.5*Math.min(dx, dy)+0.1;
        }
        return c;
    }
    static double overlap(int i) {
        double c = 0, x1 = bx[4*i], y1 = bx[4*i+1], x2 = bx[4*i+2], y2 = bx[4*i+3];
        for (int j = 0, k = 0; j < n; j++, k += 4) if (bx[k] < x2 && x1 < bx[k+2] && bx[k+1] < y2 && y1 < bx[k+3] && j != i) c += pair(i, j);
        return c;
    }
    static double edge(int i) {
        if (fixed[i]) return 0; double c = 0;
        for (double[] a : shape[i]) c += Math.max(0, EDGE-a[1])+Math.max(0, EDGE-a[2])+Math.max(0, a[3]-W+EDGE)+Math.max(0, a[4]-H+EDGE);
        return c;
    }
    static double region(int i) {
        if (regW[i] == 0) return 0; double[] r = reg[i];
        double cx = (shape[i][0][1]+shape[i][0][3])/2, cz = (shape[i][0][2]+shape[i][0][4])/2;
        return regW[i]*(Math.max(0, r[0]-cx)+Math.max(0, r[1]-cz)+Math.max(0, cx-r[2])+Math.max(0, cz-r[3]));
    }
    static double net(int k) {
        double a = 1e9, b = 1e9, c = -1e9, d = -1e9; boolean t = false, u = false, th = false; int[] P = netPart[k], Q = netPad[k];
        for (int m = 0; m < P.length; m++) { double p = px[P[m]][Q[m]], q = py[P[m]][Q[m]];
            if (p < a) a = p; if (p > c) c = p; if (q < b) b = q; if (q > d) d = q;
            if (pad[P[m]][Q[m]][2] > 0) th = true; else if (side[P[m]] == 0) t = true; else u = true; }
        double len = (c-a)+(d-b); if (P.length > 4) len *= 1+0.06*(P.length-4);
        return nw[k]*(len+(t && u && !th ? 2 : 0));
    }
    static double near(int k) { int[] q = nearI[k]; return nearW[k]*(Math.hypot(px[q[0]][q[1]]-px[q[2]][q[3]], py[q[0]][q[1]]-py[q[2]][q[3]])+(side[q[0]] != side[q[2]] ? 4 : 0)); }
    static double local(int i, int j, double lam) {           // every cost term that touches part i (and j)
        double c = lam*(overlap(i)+4*edge(i))+region(i);
        if (j >= 0) c += lam*(overlap(j)-pair(i, j)+4*edge(j))+region(j);
        for (int k : partNets[i]) c += net(k);
        if (j >= 0) for (int k : partNets[j]) { boolean dup = false; for (int m : partNets[i]) if (m == k) { dup = true; break; } if (!dup) c += net(k); }
        for (int k : nearOf[i]) c += near(k);
        if (j >= 0) for (int k : nearOf[j]) if (nearI[k][0] != i && nearI[k][2] != i) c += near(k);
        return c;
    }
    static double snap(double v) { return Math.round(v*10)/10.0; }

    public static void main(String[] a) throws Exception {
        Iterator<String> it = Files.readAllLines(Path.of(a[0])).iterator(); Scanner s;
        double secs = Double.parseDouble(a[2]); Random R = new Random(Long.parseLong(a[3])); boolean warm = a.length > 4;
        s = new Scanner(it.next()); s.useLocale(Locale.ROOT); W = s.nextDouble(); H = s.nextDouble(); n = s.nextInt(); nets = s.nextInt(); int nn = s.nextInt();
        ref = new String[n]; bx = new double[4*n]; cy = new double[n][4]; pad = new double[n][][]; padNet = new int[n][]; opp = new double[n][][]; sides = new int[n]; fixed = new boolean[n];
        reg = new double[n][4]; regW = new double[n]; x = new double[n]; y = new double[n]; rot = new int[n]; side = new int[n]; px = new double[n][]; py = new double[n][]; shape = new double[n][][];
        nw = new double[nets]; for (int k = 0; k < nets; k++) nw[k] = Double.parseDouble(it.next());
        List<List<int[]>> np = new ArrayList<>(); for (int k = 0; k < nets; k++) np.add(new ArrayList<>());
        for (int i = 0; i < n; i++) {
            s = new Scanner(it.next()); s.useLocale(Locale.ROOT); ref[i] = s.next(); fixed[i] = s.nextInt() == 1; sides[i] = s.nextInt();
            x[i] = s.nextDouble(); y[i] = s.nextDouble(); rot[i] = s.nextInt(); side[i] = s.nextInt();
            for (int k = 0; k < 4; k++) cy[i][k] = s.nextDouble(); regW[i] = s.nextDouble(); for (int k = 0; k < 4; k++) reg[i][k] = s.nextDouble();
            int m = s.nextInt(); pad[i] = new double[m][3]; padNet[i] = new int[m]; px[i] = new double[m]; py[i] = new double[m];
            for (int k = 0; k < m; k++) { for (int q = 0; q < 3; q++) pad[i][k][q] = s.nextDouble(); padNet[i][k] = s.nextInt(); if (padNet[i][k] >= 0 && nw[padNet[i][k]] > 0) np.get(padNet[i][k]).add(new int[]{i, k}); }
            m = s.nextInt(); opp[i] = new double[m][4]; for (int k = 0; k < m; k++) for (int q = 0; q < 4; q++) opp[i][k][q] = s.nextDouble();
        }
        netPart = new int[nets][]; netPad = new int[nets][];
        for (int k = 0; k < nets; k++) { netPart[k] = np.get(k).stream().mapToInt(q -> q[0]).toArray(); netPad[k] = np.get(k).stream().mapToInt(q -> q[1]).toArray(); }
        partNets = new int[n][]; for (int i = 0; i < n; i++) { final int ii = i; partNets[i] = Arrays.stream(padNet[i]).filter(k -> k >= 0 && netPart[k].length > 1).distinct().toArray(); }
        nearI = new int[nn][4]; nearW = new double[nn]; List<List<Integer>> no = new ArrayList<>(); for (int i = 0; i < n; i++) no.add(new ArrayList<>());
        for (int k = 0; k < nn; k++) { s = new Scanner(it.next()); s.useLocale(Locale.ROOT); for (int q = 0; q < 4; q++) nearI[k][q] = s.nextInt(); nearW[k] = s.nextDouble(); no.get(nearI[k][0]).add(k); no.get(nearI[k][2]).add(k); }
        nearOf = new int[n][]; for (int i = 0; i < n; i++) nearOf[i] = no.get(i).stream().mapToInt(q -> q).toArray();
        int[] mov = java.util.stream.IntStream.range(0, n).filter(i -> !fixed[i]).toArray();
        for (int i = 0; i < n; i++) refresh(i);
        long t0 = System.nanoTime(); double T0 = warm ? 1.5 : 60, T1 = 0.03, f = 0, T = T0, lam = 1, range = 50, wide = Math.max(W, H)/2; long moves = 0;
        while (f < 1) {
            if ((moves & 255) == 0) { f = (System.nanoTime()-t0)/1e9/secs; T = T0*Math.pow(T1/T0, Math.min(1, f)); lam = (warm ? 8 : 0.6)*Math.pow(warm ? 6 : 80, Math.min(1, f)); range = Math.max(0.3, (warm ? 6 : wide)*Math.pow(1-Math.min(1, f), 1.6)); }
            moves++;
            int i = mov[R.nextInt(mov.length)], j = -1; double ox = x[i], oy = y[i], jx = 0, jy = 0; int or = rot[i], os = side[i];
            int kind = R.nextInt(20);
            if (kind < 3) { j = mov[R.nextInt(mov.length)]; if (j == i || Math.hypot(x[j]-x[i], y[j]-y[i]) > 2*range+4 || side[i] != side[j] && (sides[i] != 2 || sides[j] != 2)) continue; }
            double before = local(i, j, lam);
            if (j >= 0) { jx = x[j]; jy = y[j]; x[i] = jx; y[i] = jy; x[j] = ox; y[j] = oy; if (side[i] != side[j]) { int q = side[i]; side[i] = side[j]; side[j] = q; } refresh(j); }
            else if (kind < 7) rot[i] = R.nextInt(4);
            else if (kind < 9 && sides[i] == 2) { side[i] ^= 1; x[i] = snap(x[i]+R.nextGaussian()); y[i] = snap(y[i]+R.nextGaussian()); }
            else { x[i] = snap(Math.min(W, Math.max(0, x[i]+(2*R.nextDouble()-1)*range))); y[i] = snap(Math.min(H, Math.max(0, y[i]+(2*R.nextDouble()-1)*range))); }
            refresh(i);
            double d = local(i, j, lam)-before;
            if (d > 0 && R.nextDouble() >= Math.exp(-d/T)) {
                if (j >= 0) { if (side[i] != side[j]) side[j] = side[i]; x[j] = jx; y[j] = jy; }
                x[i] = ox; y[i] = oy; rot[i] = or; side[i] = os; refresh(i); if (j >= 0) refresh(j);
            }
        }
        double wl = 0, ne = 0, re = 0, ov = 0, ed = 0; for (int k = 0; k < nets; k++) if (netPart[k].length > 1) wl += net(k); for (int k = 0; k < nn; k++) ne += near(k);
        StringBuilder bad = new StringBuilder();
        for (int i = 0; i < n; i++) { re += region(i); ed += edge(i); for (int j = 0; j < i; j++) { double q = pair(i, j); if (q > 0) { ov += q; bad.append(' ').append(ref[i]).append('/').append(ref[j]); } } }
        StringBuilder o = new StringBuilder(String.format(Locale.ROOT, "# cost %.1f wire %.1f near %.1f region %.1f edge %.2f overlap %.2f moves %d%s%n", wl+ne+re+1000*(ov+ed), wl, ne, re, ed, ov, moves, bad));
        for (int i = 0; i < n; i++) o.append(String.format(Locale.ROOT, "%s %.2f %.2f %d %d%n", ref[i], x[i], y[i], rot[i], side[i]));
        Files.writeString(Path.of(a[1]), o);
    }
}
