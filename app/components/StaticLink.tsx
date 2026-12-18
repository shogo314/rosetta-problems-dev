import Link from "next/link";
import type { ComponentProps } from "react";

export default function StaticLink(props: Omit<ComponentProps<typeof Link>, "prefetch">) {
  return <Link {...props} prefetch={false} />;
}
