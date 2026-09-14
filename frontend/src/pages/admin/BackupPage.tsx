import { useState, useRef } from "react";
import { toast } from "sonner";
import { downloadDatabaseUrl, uploadDatabase, confirmDatabaseUpload } from "@/api";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Download, Upload, TriangleAlert } from "lucide-react";

export default function BackupPage() {
  const fileInput = useRef<HTMLInputElement>(null);
  const [pending, setPending] = useState<{ name: string; remote: string } | null>(null);
  const [uploading, setUploading] = useState(false);
  const [restoring, setRestoring] = useState(false);

  const handleFile = async (file: File) => {
    setUploading(true);
    try {
      // The server checks it really is a Bartendro database before we offer to
      // swap it in, so a wrong file is rejected while the live one is untouched.
      const remote = await uploadDatabase(file);
      setPending({ name: file.name, remote });
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const handleRestore = async () => {
    if (!pending) return;
    setRestoring(true);
    try {
      await confirmDatabaseUpload(pending.remote);
      toast.success("Database restored");
      setPending(null);
      // Everything on screen came from the old database, so start clean.
      setTimeout(() => window.location.reload(), 800);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setRestoring(false);
    }
  };

  return (
    <div className="max-w-lg mx-auto px-4 py-6 space-y-6">
      <h2 className="text-2xl font-bold text-center">Backup &amp; Restore</h2>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Download a backup</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-sm text-muted-foreground">
            Every recipe, ingredient, dispenser assignment and setting, in one file. Worth taking
            before a party and before changing anything you would rather not retype.
          </p>
          {/* base-ui renders through the `render` prop rather than asChild. */}
          <Button
            variant="secondary"
            render={<a href={downloadDatabaseUrl()} download="bartendro.db" />}
          >
            <Download className="h-4 w-4" />
            Download bartendro.db
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Restore from a backup</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <Alert variant="destructive">
            <TriangleAlert />
            <AlertTitle>This replaces everything</AlertTitle>
            <AlertDescription>
              All current recipes and settings are swapped for the ones in the file. The database
              being replaced is kept as a dated copy on the machine.
            </AlertDescription>
          </Alert>

          <input
            ref={fileInput}
            type="file"
            accept=".db,application/x-sqlite3,application/octet-stream"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) handleFile(file);
            }}
          />
          <Button variant="outline" disabled={uploading} onClick={() => fileInput.current?.click()}>
            <Upload className="h-4 w-4" />
            {uploading ? "Checking file..." : "Choose a backup file"}
          </Button>
        </CardContent>
      </Card>

      <AlertDialog open={pending !== null} onOpenChange={(o) => !o && setPending(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Restore from {pending?.name}?</AlertDialogTitle>
            <AlertDialogDescription>
              That file is a valid Bartendro database. Restoring it replaces every recipe,
              ingredient and setting on this machine. The current database is kept as a dated
              backup, so this can be undone by restoring that instead.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={handleRestore} disabled={restoring}>
              {restoring ? "Restoring..." : "Replace everything"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
