// Optional "flat" look: ruled edges instead of shadows, small radii, line icons without gradients or glow.
// Everything sits under :host([look=flat]), so the default look is untouched and the switch is one attribute.
const H = ":host([look=flat])";
const RULES = `
HV{--r:8px;--shadow:none;--lift:0 8px 24px -10px rgba(19,28,23,.28)}
:host([look=flat][dark]){--lift:0 8px 24px -8px rgba(0,0,0,.7)}
HV .tm{--lift:none}
:host([look=flat][dark]) .tm{--lift:none}
HV .tm::before{display:none}
HV .tm .tile,HV .tm .tile:not(.rest):not([data-primary]){border:1px solid var(--hair-2);border-radius:8px;background:var(--tile);transition:border-color .15s,opacity .3s}
:host([look=flat][dark]) .tm .tile:not(.rest):not([data-primary]){border:1px solid var(--hair-2);background:var(--tile)}
HV .tm .tile.rest{border-style:dashed;background:transparent}
HV .tm .tile.est{border-style:dashed;border-color:color-mix(in srgb,var(--warnc) 50%,transparent)}
@media(hover:hover){HV .tm .tile:hover{transform:none;border-color:color-mix(in srgb,var(--ink) 38%,transparent)}}
HV .tm .tile:active{transform:none}
HV .tm .tile[aria-pressed=true]{border-color:var(--c);box-shadow:inset 0 0 0 1px var(--c)}
HV .tm .tile-status{height:auto;padding:0 7px;border-radius:4px;background:none;border:1px solid color-mix(in srgb,var(--c) 45%,transparent);font-weight:500}
HV .tm .jw{width:38px;height:38px;border-radius:6px;color:var(--c);background:none;border:1.5px solid var(--c);box-shadow:none}
HV .tm .jw svg{stroke-width:1.8}
HV .tm .tile.plain .jw{color:var(--mute);background:none;border-color:var(--hair-2)}
HV .tm .src .jw{width:42px;height:42px;border-radius:6px}
HV .tm .spw .now{box-shadow:0 0 0 2px var(--tile)}
HV .tm .soc-track{border-radius:2px}
HV .tm .soc-track i{border-radius:2px;background:var(--c);box-shadow:none}
HV .tm .tile[data-primary]{border:1px solid var(--hair-2);border-left:4px solid var(--c);background:var(--tile);box-shadow:none}
HV .tm .tile[data-primary] .jw{width:50px;height:50px;border-radius:8px}
HV .tm .chip{border-radius:6px}
HV .tm .hub .halo{display:none}
HV .tm .hub .disc{background:var(--surface);backdrop-filter:none;border:1px solid var(--hair-2);box-shadow:none}
HV .tm .hub .hub-own{padding:3px 8px;border-radius:4px;background:none;border:1px solid var(--hair-2);font-weight:500}
HV .tm .hub .hub-own.good{background:none;border-color:color-mix(in srgb,var(--bat) 50%,transparent)}
HV .ln .hl{display:none}
HV .ln .cm{filter:none}
HV .btn{border-radius:6px}
HV .ib{border-radius:6px}
HV .seg{border-radius:7px}
HV .seg button{border-radius:5px}
HV .seg button[aria-pressed=true],HV .seg button[aria-selected=true]{box-shadow:0 0 0 1px var(--rule-strong)}
HV dialog.ask{border-radius:10px}
HV .toast{border-radius:6px}
HV .nbtn,HV .burger{border-radius:6px}
HV .npanel{border-color:var(--rule-strong);border-radius:8px}
HV .nnew{padding:0 6px;border-radius:4px;background:none;border:1px solid color-mix(in srgb,var(--accent) 50%,transparent);font-weight:500}
HV .banner{border-radius:6px;border-left:4px solid var(--warnc)}
HV .kpis li{border-radius:6px}HV .kpi{border-radius:5px}HV .hmix .mixbar{border-radius:2px}
HV .hvt{border-radius:6px;border-color:var(--rule-strong);box-shadow:var(--lift)}
HV .ddb{border-radius:6px;border-color:var(--rule-strong)}
HV .ddm{padding:4px;border-radius:8px;border-color:var(--rule-strong)}
HV .ddm button{border-radius:5px}
HV .cico{width:30px;height:30px;border-radius:6px;background:none;border:1.5px solid var(--c)}
HV .badge{padding:2px 8px;border-radius:4px;background:none;border:1px solid color-mix(in srgb,var(--c,var(--mute)) 45%,transparent);font-weight:500}
HV .stat{border-radius:6px}
HV .chk article,HV .tc{border-radius:6px;border-left:3px solid var(--c);background:var(--surface)}
HV .tci{width:28px;height:28px;border-radius:0;background:none}
HV .tcf span{padding:2px 8px;border-radius:4px;background:none;border:1px solid color-mix(in srgb,var(--c) 40%,transparent);font-weight:500}
HV .tlo .cheap{padding:2px 8px;border-radius:4px;background:none;border:1px solid color-mix(in srgb,var(--ok) 45%,transparent);font-weight:500}
HV .wkd{border-radius:6px}
HV .wke{border-radius:6px}
HV .oncei{border-radius:6px;background:none;border:1.5px solid var(--ev)}
HV .sched .quick{border-radius:6px;background:none;border:1px solid var(--rule);border-left:3px solid var(--ev)}
HV .sched .chip{border-radius:6px}
HV .sched input[type=time],HV .sched input[type=number],HV .sched input[type=datetime-local],HV .sched select{border-radius:6px}
HV .sheet{border-color:var(--rule-strong);border-radius:10px;box-shadow:var(--lift);animation-duration:.2s;background:var(--surface)}
:host([look=flat][dark]) .sheet{border-color:var(--rule-strong);background:var(--surface)}
HV .scrim{backdrop-filter:none}
@media(max-width:1000px){HV .sheet{border-radius:10px 10px 0 0}}
HV .sheet .jw{width:38px;height:38px;border-radius:6px;color:var(--c);background:none;border:1.5px solid var(--c);box-shadow:none}
HV .sheet .jw.plain{color:var(--mute);background:none;border-color:var(--rule-strong)}
HV .sheet .stat{border-radius:6px;background:var(--surface-alt)}
HV .sheet .mixbar{border-radius:2px}
HV .sheet .members li{border-color:var(--rule)}
HV .sheet .sft{border-top-color:var(--rule)}
HV .sheet .sft .btn{border-radius:6px}
HV .set .sug .sic{width:32px;height:32px;border-radius:6px;background:none;border:1.5px solid var(--accent)}
HV .set .shead .sic{width:30px;height:30px;border-radius:6px;background:none;border:1.5px solid var(--c)}
HV .ep-field,HV .num{border-radius:6px}
HV .ep-pop{border-radius:8px}
HV .ep-pop li{border-radius:5px}
HV .set .chip{border-radius:6px}
HV .savebar{border-radius:8px}
`;
export const FLAT_STYLE = RULES.replace(/HV/g, H);
