import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

const CLOSURE_VOID = "拉回作废";
const CLOSURE_CONTINUE = "拉回续待";

export default function Policy() {
  const [pol, setPol] = useState(null);
  const [ttl, setTtl] = useState(300);
  const [auto, setAuto] = useState("是");
  const [voidR, setVoidR] = useState("否");
  const [closure, setClosure] = useState(CLOSURE_CONTINUE);
  const [freeze, setFreeze] = useState("否");
  const [msg, setMsg] = useState("");
  const [saving, setSaving] = useState(false);

  const load = async () => {
    const p = await api.policy();
    setPol(p);
    setTtl(p.ttl_sec);
    setAuto(p.auto_fire);
    setVoidR(p.void_on_reconnect);
    setClosure(p.reconnect_closure || p.拉回收口 || CLOSURE_CONTINUE);
    setFreeze(p.freeze);
  };
  useEffect(() => { load().catch(console.error); }, []);

  const save = async () => {
    setSaving(true);
    try {
      setMsg(formatResult(await api.setPolicy({
        TTL秒: ttl,
        自动投递: auto,
        重连作废: voidR,
        拉回收口: closure,
        冻结: freeze,
      })));
      await load();
    } catch (e) {
      setMsg("保存失败：" + e.message);
    } finally {
      setSaving(false);
    }
  };

  const voidMode = closure === CLOSURE_VOID;

  return (
    <div>
      <h1>规钉页</h1>
      <p className="lead">
        规钉决定链路裁决。<strong>「拉回收口」是重连口拉回离线会话时，待投遗言命运的唯一拨位</strong>；
        同页种子旧格「重连作废」（是/否）只是历史登记格，拨是拨否都不参与拉回收口；TTL 与自动投递也顶不上它。
      </p>

      <div className={"panel dial-card " + (voidMode ? "dial-void" : "dial-keep")}>
        <div className="dial-head">
          <div>
            <div className="dial-title">拉回收口 · 拨位</div>
            <div className="dial-sub">重连口用新客户端把边端拉回在线的那一拍，旧会话名下待投如何收口，只听这一格。</div>
          </div>
          <span className={"mode-tag " + (voidMode ? "tag-void" : "tag-keep")}>{closure}</span>
        </div>
        <div className="row dial-row">
          <label className="dial-label">
            拉回收口
            <select
              value={closure}
              onChange={(e) => setClosure(e.target.value)}
              aria-label="拉回收口"
              data-testid="reconnect-closure"
            >
              <option value={CLOSURE_VOID}>{CLOSURE_VOID}</option>
              <option value={CLOSURE_CONTINUE}>{CLOSURE_CONTINUE}</option>
            </select>
          </label>
          <div className="dial-hint">
            {voidMode ? (
              <>
                <b>拉回作废档：</b>确认提交拉回后，该笔待投立即置「作废」、遗言失去触发资格；
                再冲这笔投递必须返回不可投/失败，收条栏不得凭空多出成功收条；互证在途不再计入它。
              </>
            ) : (
              <>
                <b>拉回续待档：</b>拉回后会话照常回到在线，待投原样保留、遗言不标作废；
                再冲这笔投递必须成功并落下一张成功收条（收条差为一）。
              </>
            )}
          </div>
        </div>
        <div className="row">
          <button onClick={save} disabled={saving}>{saving ? "保存中…" : "保存拨位"}</button>
          <button className="secondary" onClick={load}>刷新</button>
          <span className="dial-persist">拨位落真后端 policy.reconnect_closure，服务冷加载后仍可读。</span>
        </div>
      </div>

      <div className="panel">
        <div className="dial-title" style={{ marginBottom: 12 }}>其余规钉（不裁决拉回收口）</div>
        <div className="row">
          <label>TTL秒<input type="number" value={ttl} onChange={(e) => setTtl(+e.target.value || 0)} /></label>
          <label>自动投递
            <select value={auto} onChange={(e) => setAuto(e.target.value)}>
              <option value="是">是</option><option value="否">否</option>
            </select>
          </label>
          <label>重连作废（种子旧格）
            <select value={voidR} onChange={(e) => setVoidR(e.target.value)}>
              <option value="否">否</option><option value="是">是</option>
            </select>
          </label>
          <label>冻结
            <select value={freeze} onChange={(e) => setFreeze(e.target.value)}>
              <option value="否">否</option><option value="是">是</option>
            </select>
          </label>
          <button onClick={save} disabled={saving}>保存全部规钉</button>
          <button className="secondary" onClick={load}>刷新</button>
        </div>
      </div>

      {pol && (
        <div className="kpi">
          <div className="cell">
            <div className="n" style={{ fontSize: 19 }}>{pol.reconnect_closure || pol.拉回收口}</div>
            <div className="l">拉回收口（唯一裁决）</div>
          </div>
          <div className="cell"><div className="n">{pol.ttl_sec}</div><div className="l">TTL秒</div></div>
          <div className="cell"><div className="n">{pol.auto_fire}</div><div className="l">自动投递</div></div>
          <div className="cell"><div className="n">{pol.void_on_reconnect}</div><div className="l">重连作废（旧格）</div></div>
          <div className="cell"><div className="n">{pol.freeze}</div><div className="l">冻结</div></div>
        </div>
      )}
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
