// Work out the next release with semantic-release, without publishing.
//
// Runs semantic-release in dry-run mode with only the commit analyzer
// (.releaserc.json), so it reads the Conventional Commits since the last
// v* tag and reports the next version. Everything else (version files,
// release log, tag, GitHub Release) is done by release.yml and Python.
//
// Writes version, type and last_tag to $GITHUB_OUTPUT. They are empty when
// no commit since the last tag releases.
import { appendFileSync } from "node:fs";
import semanticRelease from "semantic-release";

const result = await semanticRelease(
  { dryRun: true },
  { stdout: process.stderr, stderr: process.stderr },
);

const outputs = result
  ? {
      version: result.nextRelease.version,
      type: result.nextRelease.type,
      last_tag: result.lastRelease.gitTag ?? "",
    }
  : { version: "", type: "", last_tag: "" };

const lines = Object.entries(outputs).map(([key, value]) => `${key}=${value}`);
console.log(lines.join("\n"));
if (process.env.GITHUB_OUTPUT) {
  appendFileSync(process.env.GITHUB_OUTPUT, lines.join("\n") + "\n");
}
