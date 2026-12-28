import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

interface HealthDetail {
  version?: string;
  build?: string;
}

export default function Footer() {
  const { data } = useQuery({
    queryKey: ["health-footer"],
    queryFn: () => api.get<{ detail: HealthDetail }>("/health"),
    staleTime: 5 * 60 * 1000,
  });
  const version = data?.detail.version;
  const build = data?.detail.build;

  return (
    <footer className="app-footer">
      <span>
        © 2026{" "}
        <a href="https://github.com/mrder" target="_blank" rel="noreferrer noopener">
          mrder
        </a>{" "}
        · MIT-Lizenz ·{" "}
        <a href="https://github.com/mrder/media-duplicate-inspector" target="_blank" rel="noreferrer noopener">
          GitHub
        </a>
      </span>
      <span>
        Media Duplicate Inspector{version ? ` v${version}` : ""}
        {build ? ` · Build ${build}` : ""}
      </span>
    </footer>
  );
}
