import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import Avatar from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Separator } from "@/components/ui/separator";
import { Menu, Settings } from "lucide-react";
import StatusIndicator from "./StatusIndicator";
import ThemeToggle from "./ThemeToggle";

export default function MainNav() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const { isAuthenticated, isStaff, logout, session } = useAuth();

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
    <div className="flex items-center justify-between px-4 py-3 border-b">
      <h1
        className="text-2xl font-bold tracking-tight cursor-pointer"
        onClick={() => navigate("/")}
      >
        Bender 9000
      </h1>
      <div className="flex items-center gap-1">
        <StatusIndicator />
        <ThemeToggle />
        {isAuthenticated && isStaff && (
          <Button
            variant="ghost"
            size="icon"
            aria-label="Settings"
            title="Settings"
            onClick={() => navigate("/admin/dispensers")}
          >
            <Settings className="h-5 w-5" />
          </Button>
        )}
        {/* Who the machine thinks is standing here, and the way to your own
            account. A guest who tapped a glass gets this too -- it is how they
            put a face and a password on the name. */}
        {isAuthenticated && (
          <Button
            variant="ghost"
            size="icon"
            aria-label={`${session.user} — your account`}
            title={`${session.user} — your account`}
            onClick={() => navigate("/me")}
          >
            <Avatar name={session.user} photo={session.photo} size={28} />
          </Button>
        )}
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetTrigger render={<Button variant="ghost" size="icon" />}>
            <Menu className="h-5 w-5" />
          </SheetTrigger>
          <SheetContent side="right" className="w-[250px]">
            <SheetHeader>
              <SheetTitle>Menu</SheetTitle>
            </SheetHeader>
            <nav className="flex flex-col gap-1 pt-4">
              <Button variant="ghost" className="justify-start" onClick={() => go("/")}>
                Drinks
              </Button>
              <Separator className="my-2" />
              {isAuthenticated ? (
                <>
                  {/* A guest is authenticated and not authorised. Offering
                      them the admin pages would be a menu that lies: every
                      endpoint behind them refuses a guest. */}
                  {isStaff && (
                    <>
                      <Button
                        variant="ghost"
                        className="justify-start"
                        onClick={() => go("/admin/dispensers")}
                      >
                        Drinks admin
                      </Button>
                      <Button
                        variant="ghost"
                        className="justify-start"
                        onClick={() => go("/admin/settings")}
                      >
                        Settings
                      </Button>
                      <Separator className="my-2" />
                    </>
                  )}
                  <Button variant="ghost" className="justify-start" onClick={() => go("/me")}>
                    Your account
                  </Button>
                  <Button variant="ghost" className="justify-start" onClick={handleLogout}>
                    Logout
                  </Button>
                </>
              ) : (
                <Button variant="ghost" className="justify-start" onClick={() => go("/login")}>
                  Settings
                </Button>
              )}
            </nav>
          </SheetContent>
        </Sheet>
      </div>
    </div>
  );
}
