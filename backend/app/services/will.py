from __future__ import annotations
from app.db import db
from app.services.common import (
    now,
    row,
    rows,
    CLOSURE_VOID,
    CLOSURE_CONTINUE,
    normalize_closure,
)


def overview(device_id: int = 1) -> dict:
    with db() as conn:
        d = row(conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone())
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        closure = normalize_closure(pol.get("reconnect_closure"))
        pol["reconnect_closure"] = closure
        pol["拉回收口"] = closure
        online = conn.execute(
            "SELECT COUNT(*) AS c FROM sessions WHERE device_id=? AND state='在线'",
            (device_id,),
        ).fetchone()["c"]
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state='待投'",
            (device_id,),
        ).fetchone()["c"]
        wills = conn.execute(
            "SELECT COUNT(*) AS c FROM wills WHERE device_id=? AND state='已附着'",
            (device_id,),
        ).fetchone()["c"]
        return {
            "端": d,
            "规钉": pol,
            "在线会话": online,
            "待投条数": pending,
            "附着遗言": wills,
        }


def list_devices() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM devices ORDER BY id").fetchall())


def list_sessions(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 60").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM sessions WHERE device_id=? ORDER BY id DESC LIMIT 60",
                (device_id,),
            ).fetchall()
        )


def open_session(device_id: int, client_id: str) -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒开", "说明": "规钉冻结中"}
        cur = conn.execute(
            "INSERT INTO sessions(device_id, client_id, state, attached_will_id, opened_at) VALUES (?,?,?,?,?)",
            (device_id, client_id, "在线", None, now()),
        )
        sid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "开会话", f"{client_id}#{sid}", now()),
        )
        return row(conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone())


def list_wills(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM wills ORDER BY id DESC LIMIT 60").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM wills WHERE device_id=? ORDER BY id DESC LIMIT 60",
                (device_id,),
            ).fetchall()
        )


def attach_will(session_id: int, topic: str, payload: str, qos: int = 1, retain: str = "否") -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒附", "说明": "规钉冻结中"}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}
        if sess["state"] != "在线":
            return {"结果": "拒附", "说明": "仅在线会话可附着遗言"}
        cur = conn.execute(
            "INSERT INTO wills(device_id, session_id, topic, payload, qos, retain, state, at) VALUES (?,?,?,?,?,?,?,?)",
            (sess["device_id"], session_id, topic, payload, qos, retain, "已附着", now()),
        )
        wid = cur.lastrowid
        conn.execute("UPDATE sessions SET attached_will_id=? WHERE id=?", (wid, session_id))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "附着", f"会话{session_id}->遗言{wid}:{topic}", now()),
        )
        return row(conn.execute("SELECT * FROM wills WHERE id=?", (wid,)).fetchone())


def mark_offline(session_id: int, abnormal: bool = True) -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒断", "说明": "规钉冻结中"}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}
        if sess["state"] != "在线":
            return {"结果": "已离线", "会话": sess}
        reason = "异常断开" if abnormal else "主动卸线"
        conn.execute(
            "UPDATE sessions SET state=?, closed_at=? WHERE id=?",
            ("离线", now(), session_id),
        )
        delivery = None
        if abnormal and pol.get("auto_fire") == "是" and sess.get("attached_will_id"):
            will = row(
                conn.execute("SELECT * FROM wills WHERE id=?", (sess["attached_will_id"],)).fetchone()
            )
            if will and will["state"] == "已附着":
                cur = conn.execute(
                    "INSERT INTO deliveries(will_id, session_id, device_id, topic, payload, state, reason, at) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        will["id"],
                        session_id,
                        sess["device_id"],
                        will["topic"],
                        will["payload"],
                        "待投",
                        reason,
                        now(),
                    ),
                )
                did = cur.lastrowid
                conn.execute(
                    "UPDATE wills SET state=? WHERE id=?",
                    ("待投", will["id"]),
                )
                delivery = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
        elif not abnormal and sess.get("attached_will_id"):
            conn.execute(
                "UPDATE wills SET state=? WHERE id=?",
                ("卸线作废", sess["attached_will_id"]),
            )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "离线", f"会话{session_id}:{reason}", now()),
        )
        sess2 = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        return {"结果": "已离线", "会话": sess2, "投递": delivery, "原因": reason}


def list_deliveries(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM deliveries ORDER BY id DESC LIMIT 80").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM deliveries WHERE device_id=? ORDER BY id DESC LIMIT 80",
                (device_id,),
            ).fetchall()
        )


def flush_delivery(delivery_id: int) -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒投", "说明": "规钉冻结中"}
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"结果": "无投递", "说明": f"投递{delivery_id}不存在"}
        if d["state"] != "待投":
            note = f"投递{delivery_id}当前状态为「{d['state']}」，冲投只接受「待投」"
            if d["state"] == "作废" and "拉回作废" in (d.get("reason") or ""):
                note = (
                    f"投递{delivery_id}已按规钉页「拉回收口=拉回作废」在拉回时收口作废，"
                    "失去冲投资格，不得落收条"
                )
            return {"结果": "不可投", "说明": note, "可冲": False, "投递": d}
        conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("已投", delivery_id))
        conn.execute(
            "UPDATE wills SET state=? WHERE id=?",
            ("已投", d["will_id"]),
        )
        cur = conn.execute(
            "INSERT INTO receipts(delivery_id, code, detail, at) VALUES (?,?,?,?)",
            (delivery_id, "OK", f"主题{d['topic']}", now()),
        )
        rid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (d["device_id"], "投递", f"投递{delivery_id}->收条{rid}", now()),
        )
        return {
            "结果": "已投",
            "投递": row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()),
            "收条": row(conn.execute("SELECT * FROM receipts WHERE id=?", (rid,)).fetchone()),
        }


def void_delivery(delivery_id: int, reason: str = "作废") -> dict:
    with db() as conn:
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"结果": "无投递"}
        if d["state"] not in ("待投", "半投"):
            return {"结果": "不可作废", "投递": d}
        conn.execute(
            "UPDATE deliveries SET state=?, reason=? WHERE id=?",
            ("作废", reason, delivery_id),
        )
        conn.execute("UPDATE wills SET state=? WHERE id=?", ("作废", d["will_id"]))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (d["device_id"], "作废投递", f"投递{delivery_id}:{reason}", now()),
        )
        return {
            "结果": "已作废",
            "投递": row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()),
        }


def list_receipts(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(
                conn.execute(
                    """
                    SELECT r.* FROM receipts r
                    JOIN deliveries d ON d.id = r.delivery_id
                    ORDER BY r.id DESC LIMIT 80
                    """
                ).fetchall()
            )
        return rows(
            conn.execute(
                """
                SELECT r.* FROM receipts r
                JOIN deliveries d ON d.id = r.delivery_id
                WHERE d.device_id=?
                ORDER BY r.id DESC LIMIT 80
                """,
                (device_id,),
            ).fetchall()
        )


def _pending_markers(conn, session_id: int) -> list[dict]:
    return rows(
        conn.execute(
            "SELECT * FROM deliveries WHERE session_id=? AND state='待投' ORDER BY id",
            (session_id,),
        ).fetchall()
    )


def reconnect_preview(session_id: int, new_client_id: str | None = None) -> dict:
    """重连口的「抄录待投」底账：旧会话、拉回后客户端标识、当前拉回收口拨位、
    以及该旧会话名下全部可识别待投标记与按当前拨位算出的预览处置。
    只读，不产生任何写入——半拉回退出时页面只调它，不提交就不会落库。"""
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在，重连口找不到拉回目标"}
        closure = normalize_closure(pol.get("reconnect_closure"))
        pending = _pending_markers(conn, session_id)
        cid = (new_client_id or "").strip() or sess["client_id"]
        markers = [
            {
                "投递ID": p["id"],
                "遗言ID": p["will_id"],
                "主题": p["topic"],
                "载荷": p["payload"],
                "状态": p["state"],
                "原因": p["reason"],
            }
            for p in pending
        ]
        if closure == CLOSURE_VOID:
            plan = "拉回作废：拉回后该待投即作废、冲投不可投、不新增收条，遗言失去触发资格"
            action = "拉回作废"
        else:
            plan = "拉回续待：拉回后待投原样保留，仍可冲投成功并落下收条，遗言不标作废"
            action = "拉回续待"
        return {
            "结果": "可拉回",
            "会话": sess,
            "旧会话状态": sess["state"],
            "拉回后客户端号": cid,
            "收口拨位": closure,
            "reconnect_closure": closure,
            "重连作废旧格": pol.get("void_on_reconnect"),
            "预览处置": plan,
            "处置动作": action,
            "待投标记": markers,
            "待投数": len(markers),
        }


def reconnect(session_id: int, new_client_id: str | None = None) -> dict:
    """拉回提交：唯一裁决依据是规钉页「拉回收口」拨位 reconnect_closure。

    - 拉回作废：同一事务内把旧会话名下 state='待投' 的每一笔 d-* 置「作废」
      （原因记「拉回作废」），对应遗言 w-* 置「作废」；不写任何收条；
      作废后冲投被 flush_delivery 闸门拒绝，互证在途按投递状态自然排除。
    - 拉回续待：待投与遗言一律不动，拉回后冲投仍可成功并落收条。
    种子旧格 void_on_reconnect（重连作废 是/否）、TTL、自动投递均不参与本裁决。
    拉回本身始终新建一条「在线」会话（客户端标识取新客户端号或旧号），
    旧会话封存方式不限；全程一个事务，半拉回/异常不会留下半截状态。
    """
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒连", "说明": "规钉冻结中"}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}

        closure = normalize_closure(pol.get("reconnect_closure"))
        void_mode = closure == CLOSURE_VOID
        pending = _pending_markers(conn, session_id)
        actions = []
        marker_bits = []
        for p in pending:
            if void_mode:
                conn.execute(
                    "UPDATE deliveries SET state=?, reason=? WHERE id=? AND state='待投'",
                    ("作废", "拉回作废", p["id"]),
                )
                conn.execute(
                    "UPDATE wills SET state=? WHERE id=?",
                    ("作废", p["will_id"]),
                )
                actions.append(
                    {
                        "投递ID": p["id"],
                        "遗言ID": p["will_id"],
                        "主题": p["topic"],
                        "动作": "拉回作废",
                        "处置后状态": "作废",
                        "收条新增": 0,
                    }
                )
                marker_bits.append(f"d{p['id']}(w{p['will_id']})->作废")
            else:
                actions.append(
                    {
                        "投递ID": p["id"],
                        "遗言ID": p["will_id"],
                        "主题": p["topic"],
                        "动作": "拉回续待",
                        "处置后状态": "待投",
                        "收条新增": 0,
                    }
                )
                marker_bits.append(f"d{p['id']}(w{p['will_id']})->仍待投")

        cid = (new_client_id or "").strip() or sess["client_id"]
        cur = conn.execute(
            "INSERT INTO sessions(device_id, client_id, state, attached_will_id, opened_at) VALUES (?,?,?,?,?)",
            (sess["device_id"], cid, "在线", None, now()),
        )
        new_sid = cur.lastrowid
        # 事件读单独留一笔「拉回」：含旧->新会话、对上的客户端标识、
        # 规钉页拨位标准词「拉回收口=档」与每笔待投去向。
        detail = (
            f"拉回 旧会话{session_id}->新会话{new_sid} 客户端{cid} "
            f"拉回收口={closure} 待投{len(pending)}笔[{';'.join(marker_bits) if marker_bits else '无'}]"
        )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "重连", detail, now()),
        )
        return {
            "结果": "已重连",
            "拉回": True,
            "收口拨位": closure,
            "拉回收口": closure,
            "裁决": "拉回作废" if void_mode else "拉回续待",
            "旧会话": session_id,
            "旧会话状态": sess["state"],
            "新会话": row(conn.execute("SELECT * FROM sessions WHERE id=?", (new_sid,)).fetchone()),
            "拉回后客户端号": cid,
            # 旧键保留种子旧格的是/否登记值（仅作旁证），裁决一律以上方「拉回收口」为准。
            "规钉作废": "是" if pol.get("void_on_reconnect") == "是" else "否",
            "规钉作废旧格": "是" if pol.get("void_on_reconnect") == "是" else "否",
            "待投处置": actions,
            "收条新增": 0,
            "事件明细": detail,
        }


def get_policy() -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
    # 中文别名与 canonical 值，方便规钉页/核对脚本按页签字面读取；列名仍是 reconnect_closure。
    pol["拉回收口"] = normalize_closure(pol.get("reconnect_closure"))
    pol["reconnect_closure"] = pol["拉回收口"]
    return pol


def set_policy(**kwargs) -> dict:
    allowed = {"ttl_sec", "auto_fire", "void_on_reconnect", "reconnect_closure", "freeze"}
    fields = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
    if "reconnect_closure" in fields:
        fields["reconnect_closure"] = normalize_closure(fields["reconnect_closure"])
    if not fields:
        return get_policy()
    sets = ", ".join(f"{k}=?" for k in fields)
    with db() as conn:
        conn.execute(f"UPDATE policy SET {sets} WHERE id=1", tuple(fields.values()))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (1, '规钉', ?, ?)",
            (str(fields), now()),
        )
    return get_policy()


def list_inflight(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM inflight ORDER BY id DESC LIMIT 40").fetchall())
        return rows(
            conn.execute(
                """
                SELECT i.* FROM inflight i
                JOIN sessions s ON s.id = i.session_id
                WHERE s.device_id=?
                ORDER BY i.id DESC LIMIT 40
                """,
                (device_id,),
            ).fetchall()
        )


def half_start(session_id: int, kind: str = "投递") -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒半投", "说明": "规钉冻结中"}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话"}
        snap = (
            f"ttl={pol['ttl_sec']};auto={pol['auto_fire']};"
            f"void_old={pol['void_on_reconnect']};closure={normalize_closure(pol.get('reconnect_closure'))}"
        )
        pending = row(
            conn.execute(
                "SELECT * FROM deliveries WHERE session_id=? AND state='待投' ORDER BY id LIMIT 1",
                (session_id,),
            ).fetchone()
        )
        target = f"delivery:{pending['id']}" if pending else f"session:{session_id}"
        if pending:
            conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("半投", pending["id"]))
        cur = conn.execute(
            "INSERT INTO inflight(session_id, kind, target, state, policy_snap, at) VALUES (?,?,?,?,?,?)",
            (session_id, kind, target, "进行中", snap, now()),
        )
        hid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "半投起", f"inflight{hid}:{target}", now()),
        )
        return row(conn.execute("SELECT * FROM inflight WHERE id=?", (hid,)).fetchone())


def half_finish(inflight_id: int, success: bool = True) -> dict:
    with db() as conn:
        inf = row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone())
        if not inf:
            return {"结果": "无半投"}
        if inf["state"] != "进行中":
            return {"结果": "不可收", "半投": inf}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (inf["session_id"],)).fetchone())
        target_d = None
        if inf["target"].startswith("delivery:"):
            did = int(inf["target"].split(":")[1])
            target_d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
        # 旁路闸门：目标投递若已被拉回收口作废（或处于其他非半投态），
        # 半投无论收成功还是收失败，都不得把它改回待投/已投，更不得凭空落收条。
        if target_d is not None and target_d["state"] != "半投":
            return {
                "结果": "不可收",
                "说明": f"目标投递{target_d['id']}当前状态为「{target_d['state']}」，半投途不得改写其收口结果或落收条",
                "半投": inf,
            }
        new_state = "完成" if success else "失败回退"
        conn.execute("UPDATE inflight SET state=? WHERE id=?", (new_state, inflight_id))
        if target_d is not None:
            did = target_d["id"]
            if success:
                conn.execute(
                    "UPDATE deliveries SET state=? WHERE id=? AND state='半投'",
                    ("已投", did),
                )
                d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
                if d:
                    conn.execute("UPDATE wills SET state=? WHERE id=?", ("已投", d["will_id"]))
                    conn.execute(
                        "INSERT INTO receipts(delivery_id, code, detail, at) VALUES (?,?,?,?)",
                        (did, "OK", "半投收口", now()),
                    )
            else:
                conn.execute(
                    "UPDATE deliveries SET state=? WHERE id=? AND state='半投'",
                    ("待投", did),
                )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"] if sess else 1, "半投收", f"inflight{inflight_id}:{new_state}", now()),
        )
        return {
            "结果": new_state,
            "半投": row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone()),
        }


def list_events(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM events WHERE device_id=? ORDER BY id DESC LIMIT 100",
                (device_id,),
            ).fetchall()
        )


def get_verify(device_id: int = 1) -> dict:
    with db() as conn:
        proj = rows(
            conn.execute(
                "SELECT * FROM verify_proj WHERE device_id=? ORDER BY id DESC LIMIT 20",
                (device_id,),
            ).fetchall()
        )
        online = conn.execute(
            "SELECT COUNT(*) AS c FROM sessions WHERE device_id=? AND state='在线'",
            (device_id,),
        ).fetchone()["c"]
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state IN ('待投','半投')",
            (device_id,),
        ).fetchone()["c"]
        receipts = conn.execute(
            """
            SELECT COUNT(*) AS c FROM receipts r
            JOIN deliveries d ON d.id = r.delivery_id
            WHERE d.device_id=?
            """,
            (device_id,),
        ).fetchone()["c"]
        measured = f"在线{online}/在途{pending}/收条{receipts}"
        return {"投影列表": proj, "实测": measured, "在线": online, "在途": pending, "收条数": receipts}


def set_verify(device_id: int, kind: str, projection: str) -> dict:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO verify_proj(device_id, kind, projection, at) VALUES (?,?,?,?)",
            (device_id, kind, projection, now()),
        )
        vid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "互证投影", f"{kind}:{projection}", now()),
        )
        return row(conn.execute("SELECT * FROM verify_proj WHERE id=?", (vid,)).fetchone())
