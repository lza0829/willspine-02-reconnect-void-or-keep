import React, { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Reconnect() {
  const [sid, setSid] = useState(1);
  const [ncid, setNcid] = useState("");
  const [preview, setPreview] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [msg, setMsg] = useState("");
  const [result, setResult] = useState(null);
  const [cancelled, setCancelled] = useState(false);

  const loadPreview = useCallback(async (id = sid, cid = ncid) => {
    if (!id) return null;
    setPreviewLoading(true);
    try {
      const p = await api.reconnectPreview(id, cid || null);
      setPreview(p);
      return p;
    } catch (e) {
      setPreview({ 结果: "预览失败", 说明: e.message });
      return null;
    } finally {
      setPreviewLoading(false);
    }
  }, [sid, ncid]);

  // 进入页面 / 改会话ID 时自动抄录一次底账（只读，不产生任何提交）。
  useEffect(() => { loadPreview(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [sid]);

  const openConfirm = async () => {
    setMsg("");
    setResult(null);
    setCancelled(false);
    const p = await loadPreview();
    if (p && p.结果 === "无会话") {
      setMsg(formatResult(p));
      return;
    }
    setConfirming(true);
  };

  const cancelExit = () => {
    // 「点了确认但未落就退出」：不发重连提交，后端无任何写入；
    // 旧待投格、规钉拨位、会话簿都保持原样。再进页面会重新抄到同一份底账。
    setConfirming(false);
    setSubmitting(false);
    setResult(null);
    setCancelled(true);
    setMsg("已取消拉回：未提交重连，旧待投资格与新会话均未产生/退回（本步无后端写入）。");
    loadPreview();
  };

  const submit = async () => {
    setSubmitting(true);
    setCancelled(false);
    try {
      const data = await api.reconnect({ 会话ID: sid, 新客户端号: ncid || null });
      setResult(data);
      setMsg(formatResult(data));
      setConfirming(false);
      await loadPreview();
    } catch (e) {
      setMsg("拉回提交失败：" + e.message);
    } finally {
      setSubmitting(false);
    }
  };

  const markers = preview?.待投标记 || [];
  const closure = preview?.收口拨位;
  const voidMode = closure === "拉回作废";

  return (
    <div>
      <h1>重连口</h1>
      <p className="lead">
        旧会话异常离线后，用新客户端号把边端拉回在线。先在下方抄录该会话名下可识别待投，
        再进入确认；<strong>拉回后待投是作废还是续待，只由规钉页「拉回收口」拨位裁决</strong>，
        本页不另设裁决开关。
      </p>

      <div className="panel">
        <div className="row">
          <label>旧会话ID
            <input type="number" value={sid} onChange={(e) => setSid(+e.target.value || 0)} />
          </label>
          <label>拉回客户端号（cli-re-keep 这类）
            <input
              value={ncid}
              placeholder="如 cli-re-keep；留空沿用旧客户端号"
              onChange={(e) => setNcid(e.target.value)}
            />
          </label>
          <button className="secondary" onClick={() => loadPreview()}>抄录待投/预览</button>
          <button onClick={openConfirm}>拉回…</button>
        </div>
        <div className="row">
          <span className="dial-persist">
            {previewLoading ? "正在从真后端抄录…" : preview
              ? `底账已抄：旧会话 ${preview.会话?.id ?? sid} · ${preview.会话?.state ?? "-"} · 客户端 ${preview.会话?.client_id ?? "-"}；拉回后标识 ${preview.拉回后客户端号 || "-"}`
              : "尚未抄录"}
          </span>
        </div>
      </div>

      {preview && preview.结果 !== "无会话" && (
        <div className={"panel dial-card " + (voidMode ? "dial-void" : "dial-keep")}>
          <div className="dial-head">
            <div>
              <div className="dial-title">拉回收口拨位（读自规钉页）</div>
              <div className="dial-sub">{preview.预览处置}</div>
            </div>
            <span className={"mode-tag " + (voidMode ? "tag-void" : "tag-keep")}>{closure || "未知"}</span>
          </div>
          <div className="panel" style={{ margin: "12px 0 0", boxShadow: "none" }}>
            <table>
              <thead>
                <tr><th>待投标记(投递ID)</th><th>遗言ID</th><th>主题</th><th>状态</th><th>原因</th><th>按拨位预览处置</th></tr>
              </thead>
              <tbody>
                {markers.length === 0 && (
                  <tr><td colSpan={6}>该旧会话名下无「待投」——干净重连，两档拨位都不会清掉其附着或改成待投。</td></tr>
                )}
                {markers.map((m) => (
                  <tr key={m.投递ID}>
                    <td><strong>d-{m.投递ID}</strong>（#{m.投递ID}）</td>
                    <td>w-{m.遗言ID}（#{m.遗言ID}）</td>
                    <td>{m.主题}</td>
                    <td>{m.状态}</td>
                    <td>{m.原因 || "-"}</td>
                    <td>{voidMode ? "拉回即作废 · 冲投不可投 · 无收条" : "拉回后仍待投 · 可冲成功 · 落收条"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {confirming && (
        <div className="panel confirm-card" role="dialog" aria-label="确认拉回">
          <div className="dial-title">确认提交拉回？</div>
          <p className="lead" style={{ marginBottom: 10 }}>
            将把旧会话 <strong>#{sid}</strong> 拉回为一条「在线」新会话，客户端标识
            <strong> {ncid || preview?.会话?.client_id || "-"}</strong>；
            当前「拉回收口」=<strong>{closure}</strong>，涉及待投 {markers.length} 笔
            {markers.length ? "（" + markers.map((m) => `d-${m.投递ID}`).join("、") + "）" : ""}。
            提交在后端一个事务内完成；若现在退出/取消，不会有任何写入。
          </p>
          <div className="row">
            <button onClick={submit} disabled={submitting}>
              {submitting ? "提交中…" : "确认提交拉回"}
            </button>
            <button className="secondary" onClick={cancelExit} disabled={submitting}>
              取消并退出（不落库）
            </button>
          </div>
        </div>
      )}

      {result && result.新会话 && (
        <div className="panel">
          <div className="dial-title">拉回结果（真后端回执）</div>
          <table>
            <tbody>
              <tr><th>收口拨位</th><td>{result.拉回收口}</td></tr>
              <tr><th>旧会话</th><td>#{result.旧会话}（拉回前 {result.旧会话状态}）</td></tr>
              <tr><th>新在线会话</th><td>#{result.新会话.id} · {result.新会话.client_id} · {result.新会话.state}</td></tr>
              <tr><th>收条新增</th><td>{result.收条新增}（拉回本身绝不凭空落收条）</td></tr>
              <tr><th>事件读单笔</th><td>{result.事件明细}</td></tr>
            </tbody>
          </table>
        </div>
      )}

      {cancelled && !confirming && (
        <div className="msg">半拉回已退出：未调用重连提交。可重新点「拉回…」走确认；d 待投格与拨位仍在。</div>
      )}
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
