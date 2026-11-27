"""Telegram-style (iOS, day theme) chat renderer used by the presentation boards.

Message text and buttons are taken verbatim from the end-to-end transcript (the bot's real output);
this module only draws the phone and the chat chrome around them.
"""
from __future__ import annotations

import html

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet">')

DOODLES = """<svg xmlns='http://www.w3.org/2000/svg' width='260' height='260' viewBox='0 0 260 260' fill='none' stroke='%23284f39' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'>
<g transform='translate(18 20) rotate(-12)'><rect x='0' y='4' width='26' height='22' rx='4'/><path d='M0 11h26M7 0v7M19 0v7'/><path d='M8 18l4 3 6-7'/></g>
<g transform='translate(92 14)'><circle cx='13' cy='13' r='12'/><path d='M13 6v7l5 3'/></g>
<g transform='translate(176 26) rotate(10)'><path d='M12 31s-11-10-11-18a11 11 0 0 1 22 0c0 8-11 18-11 18z'/><circle cx='12' cy='13' r='4'/></g>
<g transform='translate(40 96) rotate(8)'><path d='M0 6a3 3 0 0 0 0 0h34v7a4 4 0 0 0 0 8v7H0v-7a4 4 0 0 0 0-8z'/><path d='M23 6v22' stroke-dasharray='3 3'/></g>
<g transform='translate(128 98) rotate(-8)'><path d='M4 22V13a10 10 0 0 1 20 0v9l3 4H1z'/><path d='M10 30a4 4 0 0 0 8 0'/></g>
<g transform='translate(204 108)'><circle cx='12' cy='12' r='11'/><path d='M7 12l3.5 3.5L17 9'/></g>
<g transform='translate(16 182) rotate(14)'><path d='M12 1l3.2 6.6 7.2 1-5.2 5.1 1.2 7.2L12 17.5l-6.4 3.4 1.2-7.2L1.6 8.6l7.2-1z'/></g>
<g transform='translate(98 186) rotate(-6)'><rect x='0' y='0' width='30' height='22' rx='4'/><path d='M1 3l14 10L29 3'/></g>
<g transform='translate(180 182) rotate(6)'><rect x='0' y='6' width='28' height='20' rx='4'/><path d='M9 6V3h10v3M0 14h28'/></g>
</svg>"""

CSS = """
.ph{--k:1;width:calc(417px*var(--k));height:calc(876px*var(--k));position:relative;flex:none}
.ph-in{position:absolute;left:0;top:0;width:417px;height:876px;transform:scale(var(--k));transform-origin:0 0}
.frame{position:absolute;inset:0;border-radius:70px;padding:4px;background:linear-gradient(150deg,#c9ced5 0%,#6c727a 18%,#3a3e44 42%,#55595f 62%,#9aa0a8 82%,#d5d9de 100%);
  box-shadow:0 0 0 1px rgba(0,0,0,.55),0 2px 1px rgba(255,255,255,.08) inset}
.bezel{position:absolute;inset:4px;border-radius:66px;background:#050607;padding:8px}
.btn-side{position:absolute;width:4px;border-radius:2px;background:linear-gradient(90deg,#3d4146,#8c9198)}
.screen{position:absolute;inset:12px;border-radius:57px;overflow:hidden;background:#b9d4ad;font-family:-apple-system,"SF Pro Text","Helvetica Neue",Arial,sans-serif;color:#000;-webkit-font-smoothing:antialiased}
.wall{position:absolute;inset:0;background:
  radial-gradient(130% 70% at 0% 0%,#e6ecc6 0%,rgba(230,236,198,0) 60%),
  radial-gradient(90% 60% at 100% 20%,#9fcaa2 0%,rgba(159,202,162,0) 70%),
  radial-gradient(110% 70% at 0% 100%,#93c3a3 0%,rgba(147,195,163,0) 65%),
  radial-gradient(100% 70% at 100% 100%,#d6dca2 0%,rgba(214,220,162,0) 65%),#b7d5ae}
.wall::after{content:"";position:absolute;inset:0;opacity:.16;background-image:url("data:image/svg+xml;utf8,__DOODLES__");background-size:260px 260px}
.island{position:absolute;top:11px;left:50%;width:124px;height:36px;margin-left:-62px;border-radius:20px;background:#000;z-index:6}
.sbar{position:absolute;top:0;left:0;right:0;height:54px;z-index:5;display:flex;align-items:center;justify-content:space-between;padding:6px 34px 0 50px;font:600 17px/1 -apple-system,"SF Pro Text",sans-serif;letter-spacing:-.2px}
.sbar .ic{display:flex;gap:6px;align-items:center}
.nav{position:absolute;top:0;left:0;right:0;height:108px;z-index:4;background:rgba(248,248,248,.86);backdrop-filter:blur(18px) saturate(160%);-webkit-backdrop-filter:blur(18px) saturate(160%);border-bottom:.5px solid rgba(0,0,0,.16)}
.nav .back{position:absolute;left:10px;top:66px;display:flex;align-items:center;gap:3px;color:#2481cc;font-size:17px}
.nav .ttl{position:absolute;left:0;right:0;top:61px;text-align:center}
.nav .ttl b{display:block;font-size:17px;font-weight:600;letter-spacing:-.25px}
.nav .ttl span{display:block;font-size:13px;color:#8e8e93;margin-top:2px}
.nav .ava{position:absolute;right:14px;top:60px;width:40px;height:40px;border-radius:50%;background:linear-gradient(160deg,#6ec7ff,#2a8ae0);display:flex;align-items:center;justify-content:center}
.chat{position:absolute;top:0;left:0;right:0;bottom:84px;z-index:2;display:flex;flex-direction:column;justify-content:flex-end;padding:0 0 8px;overflow:hidden}
.day{align-self:center;margin:8px 0 10px;padding:3px 10px;border-radius:12px;background:rgba(40,70,48,.30);color:#fff;font-size:13.5px;font-weight:600;backdrop-filter:blur(8px)}
.msg{position:relative;max-width:318px;padding:6px 12px 7px;margin-top:3px;font-size:17px;line-height:22px;letter-spacing:-.3px;border-radius:18px;word-wrap:break-word}
.msg .t::after{content:"";display:inline-block;width:var(--tw,56px);height:1px}
.msg .tm{position:absolute;right:11px;bottom:5px;font-size:11.5px;line-height:13px;letter-spacing:0;display:flex;align-items:center;gap:2px}
.in{align-self:flex-start;margin-left:8px;background:#fff;border-bottom-left-radius:6px}
.in .tm{color:#9aa3ab}
.out{align-self:flex-end;margin-right:8px;background:#e1fec6;border-bottom-right-radius:6px;--tw:72px}
.out .tm{color:#4fae4e}
.msg.tail.in::before{content:"";position:absolute;left:-6px;bottom:0;width:12px;height:16px;background:radial-gradient(circle at 0 0,transparent 11.5px,#fff 12px)}
.msg.tail.out::before{content:"";position:absolute;right:-6px;bottom:0;width:12px;height:16px;background:radial-gradient(circle at 100% 0,transparent 11.5px,#e1fec6 12px)}
.gap{height:9px;flex:none}
.msg b{font-weight:600}
.msg code{font-family:"SF Mono",Menlo,monospace;font-size:15.5px;letter-spacing:-.2px;background:rgba(0,0,0,.055);border-radius:4px;padding:0 3px;white-space:nowrap}
.msg .cmd{color:#2481cc}
.mg{align-self:flex-start;margin-left:8px;max-width:318px;display:flex;flex-direction:column;align-items:stretch}
.mg .msg{align-self:stretch;margin-left:0;max-width:none}
.kb{margin:3px 0 0;display:flex;flex-direction:column;gap:3px}
.kbr{display:flex;gap:3px}
.kbb{position:relative;flex:1;height:41px;display:flex;align-items:center;justify-content:center;padding:0 10px;border-radius:9px;background:rgba(43,82,55,.36);backdrop-filter:blur(10px) saturate(140%);color:#fff;font-size:15px;font-weight:600;letter-spacing:-.2px;white-space:nowrap}
.kbr:last-child .kbb:first-child{border-bottom-left-radius:17px}
.kbr:last-child .kbb:last-child{border-bottom-right-radius:17px}
.kbb.url::after{content:"";position:absolute;right:6px;top:6px;width:7px;height:7px;background:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 8'><path d='M1.5 6.5l5-5M2.5 1.5h4v4' stroke='white' stroke-width='1.3' fill='none' stroke-linecap='round'/></svg>") no-repeat center/contain}
.typing{color:#2481cc}
.inp{position:absolute;left:0;right:0;bottom:0;height:84px;z-index:4;background:rgba(246,246,246,.94);border-top:.5px solid rgba(0,0,0,.14);display:flex;align-items:flex-start;gap:9px;padding:8px 12px 0 10px}
.inp .menu{height:34px;padding:0 12px 0 10px;border-radius:17px;background:#2a9ef1;color:#fff;font-size:15px;font-weight:600;display:flex;align-items:center;gap:6px}
.inp .fld{flex:1;height:34px;border-radius:17px;background:#fff;border:.5px solid #d9d9dd;display:flex;align-items:center;padding:0 13px;color:#b0b0b6;font-size:17px}
.inp .home{position:absolute;left:50%;bottom:8px;width:136px;height:5px;margin-left:-68px;border-radius:3px;background:#111}
"""

ICONS = {
    "signal": '<svg width="19" height="12" viewBox="0 0 19 12"><rect x="0" y="8" width="3.2" height="4" rx="1"/><rect x="5.2" y="5.5" width="3.2" height="6.5" rx="1"/><rect x="10.4" y="3" width="3.2" height="9" rx="1"/><rect x="15.6" y="0" width="3.2" height="12" rx="1"/></svg>',
    "wifi": '<svg width="17" height="12" viewBox="0 0 17 12"><path d="M8.5 2.3c2.5 0 4.8 1 6.5 2.6l1.2-1.3A11 11 0 0 0 8.5.5 11 11 0 0 0 .8 3.6L2 4.9a9.3 9.3 0 0 1 6.5-2.6z"/><path d="M8.5 5.8c1.5 0 2.9.6 3.9 1.6l1.2-1.3a7.3 7.3 0 0 0-10.2 0l1.2 1.3c1-1 2.4-1.6 3.9-1.6z"/><path d="M8.5 9.2c.6 0 1.1.2 1.5.6L8.5 11.5 7 9.8c.4-.4.9-.6 1.5-.6z"/></svg>',
    "battery": '<svg width="27" height="13" viewBox="0 0 27 13"><rect x=".5" y=".5" width="23" height="12" rx="3.6" fill="none" stroke="currentColor" opacity=".4"/><rect x="2" y="2" width="17" height="9" rx="2.2"/><path d="M25 4.5v4c.8-.3 1.4-1.1 1.4-2s-.6-1.7-1.4-2z" opacity=".45"/></svg>',
    "chev": '<svg width="12" height="20" viewBox="0 0 12 20"><path d="M10 2L2 10l8 8" stroke="#2481cc" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "ava": '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4.5" width="18" height="16" rx="3"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/><path d="M8.5 15l2.5 2.4 4.6-4.9"/></svg>',
    "checks": '<svg width="17" height="10" viewBox="0 0 17 10" fill="none" stroke="#4fae4e" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M1 5.4l3 3L10.4 1.6"/><path d="M7.4 8.2l.6.6L14.4 1.6"/></svg>',
    "menu": '<svg width="15" height="12" viewBox="0 0 15 12" stroke="#fff" stroke-width="2" stroke-linecap="round"><path d="M1.5 1.5h12M1.5 6h12M1.5 10.5h12"/></svg>',
    "clip": '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#8e8e93" stroke-width="1.8" stroke-linecap="round"><path d="M20 11.5l-7.6 7.6a5 5 0 0 1-7.1-7.1l8.3-8.3a3.4 3.4 0 0 1 4.8 4.8l-8.3 8.3a1.7 1.7 0 0 1-2.4-2.4l7.6-7.6"/></svg>',
    "mic": '<svg width="22" height="24" viewBox="0 0 22 24" fill="none" stroke="#8e8e93" stroke-width="1.8" stroke-linecap="round"><rect x="7" y="2" width="8" height="13" rx="4"/><path d="M3.5 11.5a7.5 7.5 0 0 0 15 0M11 19v3"/></svg>',
}


def css() -> str:
    return CSS.replace("__DOODLES__", DOODLES.replace("\n", "").replace('"', "'").replace("#", "%23"))


def _bot_html(text: str) -> str:
    """The bot sends Telegram HTML (<b>, <i>, <code>) that is already escaped - keep it, turn newlines into breaks."""
    return text.replace("\n", "<br>")


def _user_html(text: str) -> str:
    safe = html.escape(text)
    if text.startswith("/"):
        return f'<span class="cmd">{safe}</span>'
    return safe


def bubble_user(text: str, time: str, tail: bool = True) -> str:
    return (f'<div class="msg out{" tail" if tail else ""}"><span class="t">{_user_html(text)}</span>'
            f'<span class="tm">{time} {ICONS["checks"]}</span></div>')


def bubble_bot(text: str, time: str, buttons: list[list[dict]] | None = None, edited: bool = False, tail: bool = True) -> str:
    stamp = f"edited {time}" if edited else time
    width = 84 if edited else 56
    out = (f'<div class="msg in{" tail" if tail and not buttons else ""}" style="--tw:{width}px">'
           f'<span class="t">{_bot_html(text)}</span><span class="tm">{stamp}</span></div>')
    if buttons:
        rows = "".join('<div class="kbr">' + "".join(
            f'<div class="kbb{" url" if "url" in b else ""}">{html.escape(b["text"])}</div>' for b in row) + "</div>"
            for row in buttons)
        out = f'<div class="mg">{out}<div class="kb">{rows}</div></div>'
    return out


def phone(items: list[str], *, clock: str, k: float = 1.0, subtitle: str = "bot", cls: str = "", style: str = "") -> str:
    chat = "".join(items)
    return f"""<div class="ph {cls}" style="--k:{k};{style}"><div class="ph-in">
  <div class="btn-side" style="left:-3px;top:178px;height:34px"></div><div class="btn-side" style="left:-3px;top:236px;height:64px"></div>
  <div class="btn-side" style="left:-3px;top:314px;height:64px"></div><div class="btn-side" style="right:-3px;top:260px;height:100px"></div>
  <div class="frame"><div class="bezel"></div></div>
  <div class="screen">
    <div class="wall"></div>
    <div class="chat">{chat}</div>
    <div class="nav"><div class="back">{ICONS["chev"]}<span>Chats</span></div>
      <div class="ttl"><b>Booking Status</b><span class="{'typing' if subtitle != 'bot' else ''}">{subtitle}</span></div>
      <div class="ava">{ICONS["ava"]}</div></div>
    <div class="sbar"><span>{clock}</span><span class="ic">{ICONS["signal"]}{ICONS["wifi"]}{ICONS["battery"]}</span></div>
    <div class="island"></div>
    <div class="inp"><div class="menu">{ICONS["menu"]}Menu</div>{ICONS["clip"]}<div class="fld">Message</div>{ICONS["mic"]}<div class="home"></div></div>
  </div></div></div>"""


def conversation(steps: list[dict], *, day: bool = True, only_last_bot: set[int] | None = None) -> list[str]:
    """Turn transcript steps into chat bubbles (customer message, then the bot's reply)."""
    items = ['<div class="day">Today</div>'] if day else []
    for i, step in enumerate(steps):
        cust, bot = step["customer"], step["bot"]
        time = step["time"]
        if cust["kind"] == "say":
            items.append(bubble_user(cust["text"], time))
            items.append('<div class="gap"></div>')
        if bot["method"] == "editMessageText" and items:
            # the tapped message is replaced in place (Telegram edits it) - drop the previous bot bubble
            while items and not items[-1].startswith(('<div class="msg in', '<div class="mg"')):
                items.pop()
            if items:
                items.pop()
            items.append(bubble_bot(bot["html"], time, bot["buttons"], edited=True))
        else:
            items.append(bubble_bot(bot["html"], time, bot["buttons"]))
        items.append('<div class="gap"></div>')
    return items[:-1]
