/**
 * Which of two reports of the machine's write count to believe.
 *
 * The same number arrives twice: pushed down the /ws/changes stream the moment
 * somebody writes, and carried by the /ws/status poll every screen is already
 * making. The stream is the one worth having and the poll is what makes it
 * fail safe, so the rule is "the stream while it is connected, the poll
 * otherwise".
 *
 * Here rather than in the context that uses it because it is the only part
 * with a decision in it, and because the two ways of getting it wrong are
 * worth writing down as tests:
 *
 *  - **Taking the larger of the two** looks obviously right and strands a
 *    screen for good. The count lives in the server's memory, so a machine
 *    that has restarted is at 1 while the screen holds 37, and a screen
 *    waiting for 38 waits all night.
 *  - **Trusting a stream that has stopped** is the failure this whole
 *    mechanism exists to prevent, arrived at from the other side: a tab a
 *    phone put to sleep can hold an EventSource that will never deliver
 *    another frame, and a screen believing it is subscribed asks nobody.
 */
export function currentRevision(
  stream: { revision: number | null; live: boolean },
  polled?: number
) {
  if (stream.live && stream.revision !== null) return stream.revision;
  return polled ?? 0;
}
