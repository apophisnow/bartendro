import { useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useIdle } from "@/hooks/useIdle";

/**
 * Log a guest out once they stop using the machine.
 *
 * A glass is how somebody says who they are, which makes tapping one both a
 * question ("whose is this?") and a claim ("these drinks are mine"). Somebody
 * who only wanted the question walks away still logged in, and the next person
 * at the machine pours on their tab.
 *
 * Only guests. Staff and admins typed a password to get in, and throwing them
 * out of a half-finished recipe because they were reading something is a worse
 * bug than the one this fixes.
 *
 * Mounted once, at the layout, rather than per page: the clock has to survive
 * moving between screens, and a guest browsing the menu is exactly the person
 * it is counting.
 *
 * And it puts the menu back, because the screen somebody walked away from is
 * not the screen to hand the next person. Whoever ordered a shot left the
 * machine on the shots page; the next one at the bar may well want a drink, and
 * a machine that opens on the last guest's errand is a machine still halfway
 * through somebody else's evening. The same reason the session ends at all.
 */
export function useGuestIdle() {
  const { session, logout } = useAuth();
  const { options: display } = useDisplayOptions();
  const navigate = useNavigate();

  useIdle(
    session.authenticated && session.role === "guest",
    Number(display.guest_idle_seconds ?? 0),
    () => {
      // Really ends the session rather than only hiding it: the point is that
      // the next person cannot pour as them, and the server decides that.
      void logout();
      // Replaced rather than pushed. Nobody asked to go here -- the clock did
      // -- so it has no business in the history of the person who did the
      // asking, and a back gesture should not undo a timeout.
      navigate("/", { replace: true });
    }
  );
}
