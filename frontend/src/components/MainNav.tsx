import { useState } from "react";
import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import Avatar from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Separator } from "@/components/ui/separator";
import { UserRound } from "lucide-react";
import StatusIndicator from "./StatusIndicator";
import ThemeToggle from "./ThemeToggle";

/**
 * The bar across the top, and the one menu behind it.
 *
 * `children` is whatever the page underneath wants in the same row -- the
 * drinks menu puts its search box and filters there. They used to be a second
 * sticky bar directly below this one, which cost a whole row of a tablet held
 * in landscape to say nothing, and left two bars competing for the top of the
 * screen. One row, and it sticks.
 *
 * That menu is about *you* -- who you are, and how you stop being it. Running
 * the machine is not here: those screens are tabs along the top of the admin
 * area, including Admin itself, because a bar cannot be set up from a
 * hamburger nobody thinks to open. What is left is the way in for somebody
 * standing at the drinks menu, which is the one thing tabs cannot offer.
 *
 * So the trigger is a face rather than three lines. It says who the machine
 * thinks is standing here -- which on a shared tablet is the thing most worth
 * saying -- and opening it is how you stop being them.
 */
export default function MainNav({ children }: { children?: ReactNode }) {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const { isAuthenticated, isStaff, logout, session } = useAuth();
  const { options: display } = useDisplayOptions();

  const go = (path: string) => {
    navigate(path);
    setOpen(false);
  };

  const handleLogout = async () => {
    await logout();
    setOpen(false);
    navigate("/");
  };

  return (
    <div className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80">
      {/* Wraps rather than squeezes. On a phone the title and the icons keep
          one line and the page's own controls drop to a second; on anything
          wider than that it is the single row it is meant to be. */}
      <div className="flex min-h-[var(--bar)] flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2">
        <h1
          className="shrink-0 cursor-pointer text-xl font-bold tracking-tight sm:text-2xl"
          onClick={() => navigate("/")}
        >
          {display.machine_name}
        </h1>

        {/* Second on a phone, in the middle everywhere else. */}
        {children && (
          <div className="order-last min-w-0 w-full sm:order-none sm:w-auto sm:flex-1">
            {children}
          </div>
        )}

        <div className="ms-auto flex shrink-0 items-center gap-1">
          <StatusIndicator />
          <ThemeToggle />
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger
              render={
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={isAuthenticated ? `${session.user} — your account` : "Your account"}
                  title={isAuthenticated ? session.user : "Your account"}
                />
              }
            >
              {isAuthenticated ? (
                <Avatar name={session.user} photo={session.photo} size={28} />
              ) : (
                <UserRound className="h-5 w-5" />
              )}
            </SheetTrigger>
            <SheetContent side="right" className="w-[250px]">
              <SheetHeader>
                {/* Bigger than the one in the bar, and beside the name rather
                  than above it. The trigger has to be small enough to sit in a
                  row of icons; here there is room to actually recognise a
                  face, which on a tablet a whole party shares is the point of
                  having one. */}
                <div className="flex items-center gap-3">
                  {isAuthenticated ? (
                    <Avatar name={session.user} photo={session.photo} size={48} />
                  ) : (
                    <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground">
                      <UserRound className="h-6 w-6" aria-hidden />
                    </span>
                  )}
                  <span className="min-w-0 flex-1">
                    <SheetTitle className="truncate">
                      {isAuthenticated ? session.user : "Not logged in"}
                    </SheetTitle>
                    {isAuthenticated && (
                      <span className="block truncate text-xs text-muted-foreground">
                        {session.role === "guest" ? "Drinking here" : session.role}
                      </span>
                    )}
                  </span>
                </div>
              </SheetHeader>
              <nav className="flex flex-col gap-1 pt-4">
                <Button variant="ghost" className="justify-start" onClick={() => go("/")}>
                  Drinks
                </Button>
                <Separator className="my-2" />
                {isAuthenticated ? (
                  <>
                    {/* The only way into the admin area from the drinks menu,
                      where there are no tabs to carry you there. A guest is
                      authenticated and not authorised, so they do not get it:
                      every endpoint behind those screens refuses them. */}
                    {isStaff && (
                      <>
                        <Button
                          variant="ghost"
                          className="justify-start"
                          onClick={() => go("/admin/dispensers")}
                        >
                          Run the bar
                        </Button>
                        <Separator className="my-2" />
                      </>
                    )}
                    <Button variant="ghost" className="justify-start" onClick={() => go("/me")}>
                      Your account
                    </Button>
                    {/* The same page, named for the thing on it. Somebody
                      wondering how they are doing is not going to look for it
                      under "your account", and it is the first card there. */}
                    {display.show_bac && (
                      <Button variant="ghost" className="justify-start" onClick={() => go("/me")}>
                        Show my BAC
                      </Button>
                    )}
                    <Button variant="ghost" className="justify-start" onClick={handleLogout}>
                      Log out
                    </Button>
                  </>
                ) : (
                  <Button variant="ghost" className="justify-start" onClick={() => go("/login")}>
                    Log in
                  </Button>
                )}
              </nav>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </div>
  );
}
