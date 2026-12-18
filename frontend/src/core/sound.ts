/** Optional sound cue on select (S7 "Sound cues", off by default: quiet libraries). */
import { useApp } from './store';

let ctx: AudioContext | null = null;

export function playCue(): void {
  if (!useApp.getState().settings.sound) return;
  try {
    ctx ??= new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = 880;
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.08);
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.09);
  } catch {
    /* audio unavailable */
  }
}

/**
 * A spoken alert (R5: bring a student's attention back to the quiz).
 *
 * Speech, not a beep. The whole point is to be understood without looking at
 * the screen - a student whose eyes have left the exam cannot read a banner,
 * and a beep means nothing in particular. `speechSynthesis` ships in every
 * target browser and needs no audio file.
 *
 * Deliberately **not** behind the "Sound cues" setting: that setting exists so
 * a select does not click in a quiet library, and an invigilation alert a
 * student can switch off is not an invigilation alert. It is announced in the
 * quiz's own copy instead, before the quiz starts.
 */
export function speak(text: string): boolean {
  try {
    const synth = window.speechSynthesis;
    if (!synth) return false;
    synth.cancel(); // never queue: a stale alert is worse than none
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 1.0;
    utterance.volume = 1.0;
    synth.speak(utterance);
    return true;
  } catch {
    return false; // no speech support: the on-screen banner still shows
  }
}
