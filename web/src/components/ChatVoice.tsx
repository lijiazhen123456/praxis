import { useEffect, useRef, useState } from "react";
import { Mic, Square, Volume2 } from "lucide-react";

type Recognition = {
  lang: string;
  start(): void;
  abort(): void;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
};

export function VoiceInput({ disabled, onText, iconOnly = false, language = "zh-CN", label = "语音输入", unavailable }: {
  disabled: boolean; onText: (text: string) => void; iconOnly?: boolean;
  language?: string; label?: string; unavailable?: string;
}) {
  const browser = window as Window & { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };
  const Recognition = browser.SpeechRecognition || browser.webkitSpeechRecognition;
  const active = useRef<Recognition>();
  const [listening, setListening] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => () => {
    if (!active.current) return;
    active.current.onend = active.current.onerror = active.current.onresult = null;
    active.current.abort();
  }, []);
  if (!Recognition) return unavailable ? <small>{unavailable}</small> : null;
  return <>
    <button type="button" className={iconOnly ? "chat-voice-icon" : "text-primary"} disabled={disabled} aria-pressed={listening}
      aria-label={listening ? "停止语音输入" : label}
      title="使用浏览器语音识别，识别结果只填入草稿"
      onClick={() => {
        if (listening) { active.current?.abort(); return; }
        setError("");
        const recognition = new Recognition();
        active.current = recognition;
        recognition.lang = language;
        recognition.onend = () => { active.current = undefined; setListening(false); };
        recognition.onerror = () => { setError("语音识别不可用，请检查麦克风权限。"); };
        recognition.onresult = event => onText(Array.from(event.results, item => item[0].transcript).join(language.startsWith("en") ? " " : ""));
        try { recognition.start(); setListening(true); }
        catch { active.current = undefined; setError("无法开启语音输入。"); }
      }}>{iconOnly ? (listening ? <Square size={17} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />) : listening ? "停止语音输入" : label}</button>
    {error && <small role="status">{error}</small>}
  </>;
}

export function ReadAnswer({ text }: { text?: string }) {
  if (!text || !("speechSynthesis" in window)) return null;
  return <button type="button" className="chat-voice-icon" aria-label="朗读答案" title="朗读答案" onClick={() => {
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "zh-CN";
    window.speechSynthesis.speak(utterance);
  }}><Volume2 size={17} aria-hidden="true" /></button>;
}

export function StopAnswer({ disabled, onClick }: { disabled?: boolean; onClick: () => void }) {
  return <button type="button" className="chat-voice-icon" aria-label="停止生成" title="停止生成"
    disabled={disabled} onClick={onClick}><Square size={16} fill="currentColor" aria-hidden="true" /></button>;
}

export function Thinking() {
  return <span>正在思考<span className="chat-thinking-dots" aria-hidden="true"><i>.</i><i>.</i><i>.</i></span></span>;
}
