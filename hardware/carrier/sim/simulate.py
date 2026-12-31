#!/usr/bin/env python3
"""Simulates the three circuits on the all-in-one board that were only ever
worked out on paper: the soft start, the sensors' power switch, and the
whole-board power cycle. Needs ngspice (brew install ngspice).

    python3 hardware/carrier/sim/simulate.py

The part values are the ones in circuit.py; if they change there, change them
here. The transistors are simple square-law models, not the makers' own, so
each run is repeated across the range a part may turn on at (its threshold
voltage) and across weak and strong examples. The AO3401A's and AO3407A's
ranges were read from their datasheets on 12/31/26 (-0.5 to -1.3 V and -1.4
to -2.4 V); the 2N7002's (1.0 to 2.5 V) is remembered, not read, so check it
before leaning on a result that is close to a limit. The Feather's enable
pin (100 k up to its regulator's input, and a regulator that does not empty
its output) is from the FeatherS3[D]'s schematic. What the charger does is
guessed at and swept. The simulation says
whether the idea holds across that spread; it does not replace a scope.
"""
import itertools, os, re, subprocess, sys, tempfile

WORK = tempfile.mkdtemp(prefix="autofov_sim_")


def run(name, deck):
    path = os.path.join(WORK, name + ".cir")
    with open(path, "w") as f:
        f.write(deck)
    out = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True).stdout
    found = {}
    for line in out.splitlines():
        m = re.match(r"^\s*(\w+)\s*=\s*([-+0-9.eE]+)", line)
        if m:
            found[m.group(1).lower()] = float(m.group(2))
        elif "failed" in line.lower() and "=" not in line:
            m = re.search(r"(\w+)", line.strip())
    return found, out


def table(title, heads, rows):
    print("\n" + title)
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(heads)]
    print("  " + "  ".join(str(h).ljust(w) for h, w in zip(heads, widths)))
    for r in rows:
        print("  " + "  ".join(str(c).ljust(w) for c, w in zip(r, widths)))


def fmt(v, unit="", scale=1.0, digits=2):
    return "-" if v is None else f"{v * scale:.{digits}f}{unit}"


# ------------------------------------------------------------------ 1. soft start
# Q20 (AO3407A) between the fuse and everything else. R22 22 k and C21 10 uF
# from source to gate, R23 10 k from the gate to ground through the power
# button, D20 a 10 V zener across gate and source.
def soft_start(vth, kp, case, cap_uF=130.0, slew_ms=10.0):
    # case: "button" = charger already at 15 V, button pressed
    #       "plug"   = button in, charger plugged in at 5 V, raised to 15 V half a second later
    if case == "button":
        # the charger comes up first and the button goes in 50 ms later; the peaks are taken from then on
        source = "Vchg src 0 PWL(0 0 5m 15)"
        button = "Vbtn ctl 0 PWL(0 0 50m 0 50.001m 1)"
        t_end, t0 = 0.4, 0.050
    else:
        source = f"Vchg src 0 PWL(0 0 1m 0 1.01m 5 500m 5 {500 + slew_ms}m 15)"
        button = "Vbtn ctl 0 DC 1"
        t_end, t0 = 0.9, 0.001
    deck = f"""soft start
{source}
{button}
Vamm src srcx 0
Rsrc srcx vbus 0.25
C20 vbus 0 1u
Rfuse vbus vbf 0.15
R22 vbf g 22k
C21 vbf g 10u
D20 g vbf DZ
R23 g sw 10k
S1 sw 0 ctl 0 BTN
M20 vm g vbf vbf PFET
Cvm vmc 0 {cap_uF}u
Resr vm vmc 0.05
Rload vm 0 150
.model BTN SW(vt=0.5 ron=0.1 roff=100Meg)
.model DZ D(bv=10 ibv=1m rs=5)
.model PFET PMOS(level=1 vto={vth} kp={kp} lambda=0.01)
.tran 20u {t_end} uic
.meas tran ipeak max i(Vamm) from={t0} to={t_end}
.meas tran t_on when v(vm)=4.5 rise=1
.meas tran t_full when v(vm)=13.5 rise=1
.meas tran ppeak max par('(v(vbf)-v(vm))*i(Vamm)') from={t0} to={t_end}
.meas tran efet integ par('(v(vbf)-v(vm))*i(Vamm)') from=0 to={t_end}
.meas tran ipeak2 max i(Vamm) from=0.45 to={t_end}
.meas tran vgs_end find par('v(vbf)-v(g)') at={t_end}
.end
"""
    m, _ = run(f"soft_{case}_{abs(vth)}_{kp}_{cap_uF}_{slew_ms}", deck)
    return m, t0


def soft_start_report():
    rows = []
    for vth, kp in itertools.product((-1.4, -1.9, -2.4), (2.5, 10.0)):
        m, t0 = soft_start(vth, kp, "button")
        rows.append((f"{vth:.1f} V", "weak" if kp < 5 else "strong", fmt(m.get("ipeak"), " A"),
                     fmt(m.get("t_full", 0) - t0 if m.get("t_full") else None, " ms", 1000, 1),
                     fmt(m.get("ppeak"), " W", 1, 1), fmt(m.get("efet"), " mJ", 1000, 1)))
    table("1a. Soft start: charger already at 15 V, power button pressed",
          ("turns on at", "example", "peak current", "supply up after", "peak heat in Q20", "energy in Q20"), rows)

    rows = []
    for slew in (50.0, 10.0, 0.33):
        for cap in (130.0, 100.0):
            m, t0 = soft_start(-1.9, 10.0, "plug", cap_uF=cap, slew_ms=slew)
            rows.append((f"{slew:g} ms", f"{cap:g} uF", fmt(m.get("ipeak"), " A"), fmt(m.get("ipeak2"), " A")))
    table("1b. Soft start: button in, plugged in at 5 V, charger steps to 15 V (Q20 is already fully on by then)",
          ("charger's rise 5 to 15 V", "capacitance", "peak at plug-in", "peak during the step to 15 V"), rows)

    # switching off: how long the board stays on after the button comes out
    deck = """soft start, switching off
Vchg src 0 DC 15
Rsrc src vbf 0.4
R22 vbf g 22k
C21 vbf g 10u ic=10
D20 g vbf DZ
M20 vm g vbf vbf PFET
Cvm vm 0 130u ic=15
Rload vm 0 150
.model DZ D(bv=10 ibv=1m rs=5)
.model PFET PMOS(level=1 vto=-1.9 kp=10 lambda=0.01)
.tran 100u 1.5 uic
.meas tran t_off when v(vm)=7.5 fall=1
.end
"""
    m, _ = run("soft_off", deck)
    print(f"\n1c. Button let out: the motor supply has halved {fmt(m.get('t_off'), ' s')} later (typical part).")


# ------------------------------------------------------------------ 2 and 3. the QT_OFF line
# One net, QT_OFF, does two jobs. Q22 (AO3401A) switches the sensors' 3.3 V,
# with R38 100 k and C43 100 nF on its gate; Q23 and R45 (100 ohm) empty the
# switched rail. R49 100 k charges C45 10 uF; Q25 pulls the Feather's enable
# pin down to QT_OFF once C45 is charged and QT_OFF goes low; Q27 and R56
# (100 ohm) empty the 3.3 V rail. R39 1 k holds QT_OFF low.
def qt_deck(pwl, t_end, vth_n, kp_n, vth_p, en_pull, en_to, trickle, extra):
    return f"""QT_OFF line
V5 v5 0 DC 5
Vreg vreg 0 DC 3.3
* the Feather's regulator: on while its enable pin is above 0.9 V, and it does not empty its output when off
Sreg vreg v33 en 0 REG
Crail v33 0 40u ic=3.3
Rrail v33 0 22
Rtrickle v5 v33 {trickle}
* its enable pin, pulled up inside the Feather
Ren {en_to} en {en_pull}
Cen en 0 100n ic=3.3
* the firmware's pin: it only drives while the rail is alive
Vfw fw 0 PWL({pwl})
Sgpio fw qtoff v33 0 GPIO
Desd qtoff v33 DPIN
R39 qtoff 0 1k
* the sensors' switch
R38 qtoff qtgate 100k
C43 qtgate v33 100n ic=-3.3
M22 qt3v3 qtgate v33 v33 PFET
M23 qtdrain qtoff 0 0 NFET
R45 qt3v3 qtdrain 100
Cqt qt3v3 0 20u ic=3.3
Rqt qt3v3 0 660
* the power cycle
R49 qtoff pc 100k
C45 pc 0 10u ic=0
M25 en pc qtoff qtoff NFET
M27 bleed pc 0 0 NFET
R56 v33 bleed 100
.model REG SW(vt=0.9 vh=0.1 ron=0.3 roff=20Meg)
.model GPIO SW(vt=2.2 vh=0.2 ron=30 roff=100Meg)
.model DPIN D(is=1e-14 rs=20)
.model NFET NMOS(level=1 vto={vth_n} kp={kp_n} lambda=0.01)
.model PFET PMOS(level=1 vto={vth_p} kp=5 lambda=0.01)
.tran 50u {t_end} uic
{extra}
.end
"""


def sensor_reset_report():
    # five restarts, a second apart, the fastest the firmware allows
    pwl = "0 0 " + " ".join(f"{0.1 + n}s 0 {0.1001 + n}s 3.3 {0.185 + n}s 3.3 {0.1851 + n}s 0" for n in range(5))
    meas = """.meas tran qt_min min v(qt3v3) from=0.1 to=0.2
.meas tran t_fall when v(qt3v3)=0.3 fall=1
.meas tran t_rise when v(qt3v3)=3.0 rise=1
.meas tran inrush max par('-i(Vreg)') from=0.186 to=0.25
.meas tran idle find par('-i(Vreg)') at=0.09
.meas tran rail_dip min v(v33) from=0.186 to=0.25
.meas tran pc_first max v(pc) from=0 to=0.5
.meas tran pc_fifth max v(pc) from=0 to=5
.meas tran rail_min min v(v33) from=0 to=5"""
    rows = []
    for vth_p in (-0.5, -0.9, -1.3):
        m, _ = run(f"qt_reset_{abs(vth_p)}", qt_deck(pwl, 5.0, 1.6, 0.06, vth_p, "100k", "v5", "20k", meas))
        off = (m["t_rise"] - m["t_fall"]) if "t_rise" in m and "t_fall" in m else None
        rows.append((f"{vth_p:.1f} V", fmt(m.get("qt_min"), " V"), fmt(off, " ms", 1000, 0),
                     fmt((m.get("inrush", 0) - m.get("idle", 0)) if "inrush" in m else None, " A"),
                     fmt(m.get("rail_dip"), " V"), fmt(m.get("pc_first"), " V"), fmt(m.get("pc_fifth"), " V"),
                     fmt(m.get("rail_min"), " V")))
    table("2. Restarting the sensors: an 85 ms pulse, then four more a second apart",
          ("Q22 turns on at", "sensor rail falls to", "stays off for", "inrush coming back", "3.3 V dips to",
           "C45 after one", "C45 after five", "3.3 V lowest"), rows)


def power_cycle_report():
    pwl = "0 0 0.1s 0 0.1001s 3.3 3.3s 3.3 3.3001s 0"
    meas = """.meas tran pc_armed find v(pc) at=3.299
.meas tran bleed_from when v(pc)='VTH' rise=1
.meas tran rail_armed find v(v33) at=3.299
.meas tran t_dead when v(v33)=0.3 fall=1
.meas tran rail_low min v(v33) from=3.3 to=8
.meas tran en_low min v(en) from=3.3 to=8
.meas tran t_back when v(v33)=3.0 rise=1 td=3.31
.meas tran rail_end find v(v33) at=7.9"""
    rows = []
    # The FeatherS3[D]'s enable pin has 100 k up to its regulator's input (R10 on its schematic).
    # The last two lines are what a stronger pull-up would do, to show how much is in hand.
    for vth_n, kp_n, en_pull in ((1.0, 0.06, "100k"), (1.6, 0.06, "100k"), (2.5, 0.06, "100k"), (2.5, 0.02, "100k"),
                                 (2.5, 0.02, "30k"), (2.5, 0.02, "10k")):
        for en_to in ("v5",):
            m, out = run(f"pc_{vth_n}_{kp_n}_{en_pull}",
                         qt_deck(pwl, 8.0, vth_n, kp_n, -0.9, en_pull, en_to, "20k", meas.replace("'VTH'", str(vth_n))))
            dead = m.get("t_dead")
            back = m.get("t_back")
            rows.append((f"{vth_n:.1f} V" + (" weak" if kp_n < 0.05 else ""), en_pull, fmt(m.get("pc_armed"), " V"),
                         fmt(m.get("bleed_from", 0) - 0.1 if "bleed_from" in m else None, " s"),
                         fmt(m.get("rail_armed"), " V"),
                         fmt(dead - 3.3 if dead else None, " ms", 1000, 1) if dead else "never",
                         fmt(m.get("rail_low"), " V"), fmt(m.get("en_low"), " V"),
                         fmt(back - dead if back and dead else None, " s") if back else "never",
                         fmt(m.get("rail_end"), " V")))
    table("3. Power-cycling the board: QT_OFF held high 3.2 s, then driven low",
          ("Q25/Q27 turn on at", "enable pull-up", "C45 when armed", "bleed starts after", "3.3 V while arming",
           "3.3 V dead after", "3.3 V falls to", "enable pin held at", "power back after", "3.3 V at the end"), rows)


if __name__ == "__main__":
    if subprocess.run(["which", "ngspice"], capture_output=True).returncode != 0:
        sys.exit("ngspice is not installed: brew install ngspice")
    soft_start_report()
    sensor_reset_report()
    power_cycle_report()
    print(f"\n(the decks and nothing else are in {WORK})")
