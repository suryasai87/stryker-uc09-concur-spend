import { Compass } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { EmptyState } from "../components/ui";

export default function NotFound() {
  const { pathname } = useLocation();
  return (
    <div className="mx-auto max-w-xl pt-10">
      <EmptyState icon={<Compass size={18} aria-hidden />} title="Page not found"
        detail={<>Nothing lives at <code className="font-mono">{pathname}</code>. Every page is listed in the sidebar.</>}
        action={<Link to="/" className="mt-2 text-ui-sm font-semibold text-primary hover:underline">Go to How It Works</Link>} />
    </div>
  );
}
