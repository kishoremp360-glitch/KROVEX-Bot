"""High-fidelity HTML transcript generator for Discord support tickets (Ticket Tool Parity)."""
from __future__ import annotations

import html
import io
from datetime import datetime, timezone
from typing import Any, List

import discord

from bot.utils.embeds import COLOR_PRIMARY, UI_FONT_BODY, UI_FONT_HEADING, UI_FONT_MONOSPACE


async def generate_transcript(channel: discord.TextChannel, limit: int = 500) -> discord.File:
    """Read channel message history and format into a modern, dark-mode Discord-styled HTML transcript."""
    messages: List[discord.Message] = []
    async for msg in channel.history(limit=limit, oldest_first=True):
        messages.append(msg)

    primary_hex = f"#{COLOR_PRIMARY:06x}"
    html_lines = [
        "<!DOCTYPE html>",
        "<html lang='en'>",
        "<head>",
        "  <meta charset='UTF-8'>",
        "  <meta name='viewport' content='width=device-width, initial-scale=1.0'>",
        f"  <title>Ticket Transcript — #{html.escape(channel.name)}</title>",
        "  <style>",
        f"    body {{ font-family: '{UI_FONT_BODY}', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background: radial-gradient(circle at 15% 15%, rgba(139,92,246,0.18), transparent 35%), radial-gradient(circle at 85% 20%, rgba(34,211,238,0.12), transparent 30%), #090812; color: #dcddde; margin: 0; padding: 24px; }}",
        f"    .header {{ background: rgba(25,22,44,0.58); backdrop-filter: blur(20px) saturate(170%); -webkit-backdrop-filter: blur(20px) saturate(170%); border: 1px solid rgba(255,255,255,0.14); border-left: 4px solid {primary_hex}; padding: 18px 24px; border-radius: 18px; margin-bottom: 24px; box-shadow: 0 12px 32px rgba(0,0,0,0.45), inset 0 1px 0 rgba(255,255,255,0.12); }}",
        f"    .header h1 {{ font-family: '{UI_FONT_HEADING}', sans-serif; margin: 0 0 8px 0; font-size: 22px; color: #c084fc; }}",
        "    .header p { margin: 0; font-size: 13px; color: #94a3b8; }",
        "    .message-container { display: flex; flex-direction: column; gap: 12px; }",
        "    .message { display: flex; gap: 14px; background: rgba(22,20,38,0.52); backdrop-filter: blur(18px) saturate(160%); -webkit-backdrop-filter: blur(18px) saturate(160%); padding: 14px 18px; border-radius: 16px; border: 1px solid rgba(255,255,255,0.10); box-shadow: inset 0 1px 0 rgba(255,255,255,0.08); transition: background 0.15s; }",
        "    .message:hover { background: rgba(30,27,52,0.66); }",
        "    .avatar-wrapper { flex-shrink: 0; }",
        "    .avatar-img { width: 42px; height: 42px; border-radius: 50%; object-fit: cover; background: #2c2942; }",
        "    .avatar-fallback { width: 42px; height: 42px; border-radius: 50%; background: #3b2d54; display: flex; align-items: center; justify-content: center; font-weight: bold; color: #c084fc; font-size: 14px; }",
        "    .content { display: flex; flex-direction: column; gap: 6px; width: 100%; min-width: 0; }",
        "    .author-line { font-weight: 600; color: #f1f5f9; font-size: 15px; display: flex; align-items: center; gap: 8px; }",
        f"    .bot-tag {{ background: {primary_hex}; color: #ffffff; font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 4px; text-transform: uppercase; letter-spacing: 0.5px; }}",
        "    .timestamp { font-size: 11px; color: #64748b; font-weight: 400; margin-left: 4px; }",
        "    .text { font-size: 14px; color: #cbd5e1; word-break: break-word; line-height: 1.5; }",
        f"    code {{ font-family: '{UI_FONT_MONOSPACE}', 'Fira Code', monospace; background: #1e1b30; padding: 2px 5px; border-radius: 4px; font-size: 12px; color: #f472b6; }}",
        f"    pre {{ font-family: '{UI_FONT_MONOSPACE}', monospace; background: #0b0a12; border: 1px solid #232035; border-radius: 6px; padding: 12px; overflow-x: auto; font-size: 13px; color: #e2e8f0; }}",
        "    .attachment-card { display: inline-flex; align-items: center; gap: 8px; margin-top: 6px; padding: 6px 12px; background: #1c192e; border: 1px solid #332d52; border-radius: 6px; font-size: 12px; }",
        "    .attachment-card a { color: #c084fc; text-decoration: none; font-weight: 500; }",
        "    .attachment-card a:hover { text-decoration: underline; }",
        "    .embed-card { border-left: 4px solid #9d4edd; background: #171526; padding: 12px 16px; border-radius: 4px; margin-top: 8px; max-width: 600px; display: flex; flex-direction: column; gap: 6px; }",
        "    .embed-title { font-weight: 700; color: #e9d5ff; font-size: 14px; }",
        "    .embed-desc { font-size: 13px; color: #cbd5e1; line-height: 1.4; }",
        "    .embed-field { margin-top: 4px; }",
        "    .embed-field-name { font-weight: 600; color: #94a3b8; font-size: 12px; }",
        "    .embed-field-val { font-size: 13px; color: #f1f5f9; }",
        "  </style>",
        "</head>",
        "<body>",
        "  <div class='header'>",
        f"    <h1>🎫 Ticket Transcript: #{html.escape(channel.name)}</h1>",
        f"    <p>Channel ID: <code>{channel.id}</code> | Server: <strong>{html.escape(channel.guild.name)}</strong> ({channel.guild.id}) | "
        f"Exported: <strong>{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}</strong> | Messages: <strong>{len(messages)}</strong></p>",
        "  </div>",
        "  <div class='message-container'>",
    ]

    for m in messages:
        author_name = html.escape(m.author.display_name)
        time_str = m.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
        bot_badge = "<span class='bot-tag'>BOT</span>" if m.author.bot else ""
        avatar_url = m.author.display_avatar.url if m.author.display_avatar else None

        avatar_markup = (
            f"<img class='avatar-img' src='{avatar_url}' alt='{author_name}'>"
            if avatar_url
            else f"<div class='avatar-fallback'>{author_name[:2].upper()}</div>"
        )

        content_escaped = (
            html.escape(m.clean_content).replace("\n", "<br>")
            if m.clean_content
            else "<em>(No text content)</em>"
        )

        # Attachments
        attachments_html = ""
        if m.attachments:
            att_elements = []
            for a in m.attachments:
                safe_filename = html.escape(a.filename)
                att_elements.append(
                    f"<div class='attachment-card'>📎 <a href='{a.url}' target='_blank' rel='noopener noreferrer'>{safe_filename}</a> ({round(a.size / 1024, 1)} KB)</div>"
                )
            attachments_html = "".join(att_elements)

        # Embeds
        embeds_html = ""
        if m.embeds:
            for emb in m.embeds:
                emb_color = f"#{emb.color.value:06x}" if emb.color else primary_hex
                emb_title = f"<div class='embed-title'>{html.escape(emb.title)}</div>" if emb.title else ""
                emb_desc = f"<div class='embed-desc'>{html.escape(emb.description)}</div>" if emb.description else ""
                fields_html = ""
                if emb.fields:
                    f_lines = [
                        f"<div class='embed-field'><div class='embed-field-name'>{html.escape(f.name)}</div><div class='embed-field-val'>{html.escape(f.value)}</div></div>"
                        for f in emb.fields
                    ]
                    fields_html = "".join(f_lines)

                embeds_html += f"<div class='embed-card' style='border-left-color: {emb_color};'>{emb_title}{emb_desc}{fields_html}</div>"

        html_lines.append(f"""    <div class='message'>
      <div class='avatar-wrapper'>{avatar_markup}</div>
      <div class='content'>
        <div class='author-line'>{author_name} {bot_badge} <span class='timestamp'>{time_str}</span></div>
        <div class='text'>{content_escaped}</div>
        {attachments_html}
        {embeds_html}
      </div>
    </div>""")

    html_lines.extend(["  </div>", "</body>", "</html>"])
    full_html = "\n".join(html_lines)
    buf = io.BytesIO(full_html.encode("utf-8"))
    buf.seek(0)
    return discord.File(buf, filename=f"transcript-{channel.name}-{channel.id}.html")


async def setup(bot: Any) -> None:
    """Extension dummy setup."""
    pass
