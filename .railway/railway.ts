// Railway infrastructure for Skorbord (Infrastructure as Code).
//
//   railway config plan    # preview changes (read-only)
//   railway config apply   # apply them to the linked environment
//
// Code is deployed by GitHub Actions (`railway up` in the `deploy` job of
// .github/workflows/ci.yml) after CI passes on `main`. Railway has no access to the
// GitHub repo, so the service has no source here. This file only describes infrastructure.
//
// IMPORTANT: anything missing from `resources` is deleted on apply, including the
// volume holding the game database and photos. Never remove `data`.
import { defineRailway, preserve, project, service, volume } from "railway/iac";

// EU West (Amsterdam), closest to the UK. The service and its volume share a region.
const VOLUME_REGION = "europe-west4";
const SERVICE_REGION = "europe-west4-drams3a"; // Railway's deploy-region ID for the same place

export default defineRailway(() => {
  // SQLite database + uploaded photos.
  const data = volume("skorbord-data", { region: VOLUME_REGION, sizeMB: 1024 });

  const app = service("skorbord", {
    build: { builder: "DOCKERFILE", dockerfilePath: "Dockerfile" },
    healthcheck: "/api/health",
    healthcheckTimeout: 60,
    // Must stay 1: the SSE broker is in-process and SQLite lives on one volume.
    replicas: { [SERVICE_REGION]: 1 },
    volumeMounts: { "/data": data },
    env: {
      // Set once out-of-band (`railway variables`) and kept here by reference.
      ADMIN_KEY: preserve(),
    },
  });

  return project("skorbord", { resources: [app, data] });
});
