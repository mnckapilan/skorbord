// Railway infrastructure for Skorbord (Infrastructure as Code).
//
//   railway config plan    # preview changes (read-only)
//   railway config apply   # apply them to the linked environment
//
// Code deploys happen via Railway's GitHub integration on push to `main`.
// This file only describes the infrastructure. Railway builds the root Dockerfile.
//
// IMPORTANT: anything missing from `resources` is deleted on apply, including the
// volume holding the game database and photos. Never remove `data`.
import { defineRailway, github, preserve, project, service, volume } from "railway/iac";

export default defineRailway(() => {
  // SQLite database + uploaded photos. Closest region to the UK.
  const data = volume("skorbord-data", { region: "europe-west4", sizeMB: 1024 });

  const app = service("skorbord", {
    source: github("mnckapilan/skorbord", { branch: "main" }),
    healthcheck: "/api/health",
    healthcheckTimeout: 60,
    // Must stay 1: the SSE broker is in-process and SQLite lives on one volume.
    replicas: 1,
    volumeMounts: { "/data": data },
    env: {
      // Set once out-of-band (`railway variables`) and kept here by reference.
      ADMIN_KEY: preserve(),
    },
  });

  return project("skorbord", { resources: [app, data] });
});
