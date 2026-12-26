import { useEffect, useRef, useState } from "react";
import { Mic, Square, Volume2 } from "lucide-react";
type Recognition = {
  lang: string;
  start: () => void;
  abort: () => void;
  onresult: (e: {
    results: ArrayLike<ArrayLike<{ transcript: string }>>;
  }) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
};
type Engine = new () => Recognition;
const browser = window as Window & {
  SpeechRecognition?: Engine;
  webkitSpeechRecognition?: Engine;
};
export function Voice({
  draft,
  reply,
  busy,
  write,
}: {
  draft: string;
  reply?: string;
  busy: boolean;
  write: (s: string) => void;
}) {
  const engine = browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
  const mic = useRef<Recognition | null>(null);
  const [listening, listen] = useState(false),
    [notice, note] = useState(""),
    [speaking, speak] = useState(false);
  const [language, choose] = useState("en-IN");
  useEffect(
    () => () => {
      const r = mic.current;
      mic.current = null;
      r?.abort();
      window.speechSynthesis?.cancel();
    },
    [],
  );
  function dictate() {
    if (mic.current) {
      const r = mic.current;
      mic.current = null;
      r.abort();
      listen(false);
      note("Canceled. Type or try again.");
      return;
    }
    if (!engine) {
      note("Voice unavailable. Type your request instead.");
      return;
    }
    try {
      const r = new engine();
      mic.current = r;
      r.lang = language;
      r.onresult = (e) => {
        if (mic.current !== r) return;
        const text = e.results[0]?.[0]?.transcript?.trim();
        if (text && text.length <= 1000) {
          write(text);
          note("Review the transcript before sending.");
        } else note("Couldn’t transcribe. Please type instead.");
      };
      r.onerror = (e) => {
        if (mic.current === r)
          note(
            ["not-allowed", "service-not-allowed"].includes(e.error)
              ? "Microphone blocked. You can still type."
              : "Couldn’t hear that. Type or try again.",
          );
      };
      r.onend = () => {
        if (mic.current === r) {
          mic.current = null;
          listen(false);
          note((old) =>
            old === "Listening…" ? "No transcript. Please type instead." : old,
          );
        }
      };
      listen(true);
      note("Listening…");
      r.start();
    } catch {
      mic.current = null;
      listen(false);
      note("Voice unavailable. Please type instead.");
    }
  }
  function read() {
    if (speaking) {
      window.speechSynthesis.cancel();
      speak(false);
      return;
    }
    if (!reply) return;
    try {
      const utterance = new SpeechSynthesisUtterance(reply);
      utterance.lang = "en-IN";
      utterance.onend = () => speak(false);
      utterance.onerror = () => {
        speak(false);
        note("Audio unavailable. Read the reply above.");
      };
      speak(true);
      window.speechSynthesis.speak(utterance);
    } catch {
      speak(false);
      note("Audio unavailable. Read the reply above.");
    }
  }
  return (
    <div className="voice">
      <button
        type="button"
        title="Your browser may process audio online"
        disabled={!listening && (!!draft || busy || speaking)}
        onClick={dictate}
      >
        {listening ? <Square size={15} /> : <Mic size={15} />}
        {listening ? "Cancel" : "Dictate"}
      </button>
      {engine && (
        <select
          aria-label="Dictation language"
          disabled={listening}
          value={language}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="en-IN">EN India</option>
          <option value="hi-IN">हिन्दी</option>
        </select>
      )}
      {reply && window.speechSynthesis && (
        <button type="button" disabled={listening} onClick={read}>
          <Volume2 size={15} />
          {speaking ? "Stop audio" : "Read reply"}
        </button>
      )}
      <span role="status">{notice}</span>
    </div>
  );
}
