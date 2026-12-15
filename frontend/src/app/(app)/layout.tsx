import { AuthProvider } from "@/contexts/AuthContext";
import { QueryProvider } from "@/components/providers/QueryProvider";

/**
 * Providers of the application itself (server data cache and session). The documentation sits
 * outside this group, so reading the docs never calls the API.
 *
 * Args:
 *     children (React.ReactNode): The application page.
 *
 * Returns:
 *     JSX.Element: The page wrapped in its providers.
 */
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    // [Order] Query cache wraps auth so logout can clear cached workspace data
    <QueryProvider>
      <AuthProvider>{children}</AuthProvider>
    </QueryProvider>
  );
}
