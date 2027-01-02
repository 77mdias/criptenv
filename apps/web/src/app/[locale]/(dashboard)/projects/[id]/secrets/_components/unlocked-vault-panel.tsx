import { useTranslations } from "next-intl";
import { KeyRound, Search } from "lucide-react";
import { SecretsTable } from "@/components/shared/secrets-table";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import type { DecryptedSecret } from "@/components/shared/secret-row";

interface UnlockedVaultPanelProps {
  /** Only the ones the search leaves visible. */
  secrets: DecryptedSecret[];
  /** How many the environment has, search aside. */
  total: number;
  query: string;
  onQueryChange: (query: string) => void;
  environmentName: string;
  /** CLI command shown when the environment has no secrets yet */
  emptyCommand?: string;
  busy: boolean;
  canManageSecrets: boolean;
  selectedKeys?: string[];
  onSelectChange?: (secret: DecryptedSecret, selected: boolean) => void;
  onSelectAllChange?: (selected: boolean) => void;
  onClearSelection?: () => void;
  onBulkDelete?: () => void;
  onReveal: (secret: DecryptedSecret) => Promise<boolean>;
  onCopy: (secret: DecryptedSecret) => void;
  onEdit: (secret: DecryptedSecret) => void;
  onDelete: (secret: DecryptedSecret) => void;
  onCreate: () => void;
  onRotate: (secret: DecryptedSecret) => void;
  onSetExpiration: (secret: DecryptedSecret) => void;
  onOpenDetails: (secret: DecryptedSecret) => void;
  onLock: () => void;
}

export function UnlockedVaultPanel({
  secrets,
  total,
  query,
  onQueryChange,
  environmentName,
  emptyCommand,
  busy,
  canManageSecrets,
  selectedKeys,
  onSelectChange,
  onSelectAllChange,
  onClearSelection,
  onBulkDelete,
  onReveal,
  onCopy,
  onEdit,
  onDelete,
  onCreate,
  onRotate,
  onSetExpiration,
  onOpenDetails,
  onLock,
}: UnlockedVaultPanelProps) {

  const t = useTranslations("secrets.panel");
  const tTable = useTranslations("secrets.table");
  return (
    <Card className="overflow-hidden p-0">
      <div className="flex items-center justify-between gap-3 border-b border-(--border) px-4 py-3">
        <div className="flex items-start gap-2 text-xs text-(--text-muted)">
          <KeyRound className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <div>
            <p className="font-mono">{t("unlockedNotice")}</p>
            <p className="mt-0.5">{t("accessNotice")}</p>
          </div>
        </div>
        <Button variant="ghost" size="sm" onClick={onLock}>
          {t("lock")}
        </Button>
      </div>
      {total > 0 && (
        <div className="border-b border-(--border) px-4 py-3">
          <Input
            type="search"
            icon={Search}
            aria-label={tTable("search")}
            placeholder={tTable("search")}
            value={query}
            onChange={(event) => onQueryChange(event.target.value)}
          />
        </div>
      )}
      {busy ? (
        <div className="space-y-0">
          {[1, 2, 3].map((item) => (
            <div
              key={item}
              className="border-b border-(--border) px-6 py-4 last:border-0"
            >
              <Skeleton className="h-4 w-40" />
              <Skeleton className="mt-2 h-3 w-64" />
            </div>
          ))}
        </div>
      ) : secrets.length === 0 && total > 0 ? (
        <p role="status" className="px-6 py-10 text-center text-sm text-(--text-secondary)">
          {tTable("noMatch", { query: query.trim() })}
        </p>
      ) : (
        <SecretsTable
          secrets={secrets}
          environmentName={environmentName}
          emptyCommand={emptyCommand}
          canManageSecrets={canManageSecrets}
          selectedKeys={selectedKeys}
          onSelectChange={onSelectChange}
          onSelectAllChange={onSelectAllChange}
          onClearSelection={onClearSelection}
          onBulkDelete={onBulkDelete}
          onReveal={onReveal}
          onCopy={onCopy}
          onEdit={onEdit}
          onDelete={onDelete}
          onCreate={onCreate}
          onRotate={onRotate}
          onSetExpiration={onSetExpiration}
          onOpenDetails={onOpenDetails}
        />
      )}
    </Card>
  );
}
