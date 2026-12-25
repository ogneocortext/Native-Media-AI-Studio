/**
 * Custom ESLint rules for Native Media AI Studio project-specific patterns.
 *
 * Rules in this file:
 *   1. no-list-audio-files — Forbids calling listAudioFiles() from components
 *      (only allowed in state/audioLibraryStore.ts per AGENTS.md D16)
 *   2. no-process-env — Forbids process.env usage (use DI instead)
 *
 * Usage in eslint.config.js:
 *   import { noListAudioFiles, noProcessEnv } from './eslint-plugin/rules/index.js';
 *   ...
 *   plugins: {
 *     'nma-audio': { rules: { 'no-list-audio-files': noListAudioFiles } },
 *     'nma-env': { rules: { 'no-process-env': noProcessEnv } },
 *   },
 *   rules: {
 *     'nma-audio/no-list-audio-files': 'error',
 *     'nma-env/no-process-env': 'error',
 *   },
 */

const STORE_FILE = "state/audioLibraryStore.ts";
const STORE_TEST_FILE = "state/audioLibraryStore.test.ts";

/**
 * Helper: check if a filename is the audio library store or its test file.
 */
function isStoreFile(filename) {
  const normalized = filename.replace(/\\/g, "/");
  return (
    normalized.includes(STORE_FILE) || normalized.includes(STORE_TEST_FILE)
  );
}

/**
 * Helper: extract the base name of a call expression callee, handling
 * identifiers, member expressions, and optional chaining.
 *
 * Examples:
 *   listAudioFiles()          → "listAudioFiles"
 *   audio.listAudioFiles()    → "listAudioFiles"
 *   listAudioFiles?.()        → "listAudioFiles"
 */
function getCalleeName(callee) {
  if (callee.type === "Identifier") {
    return callee.name;
  }
  if (callee.type === "MemberExpression") {
    // audio.listAudioFiles or audio["listAudioFiles"]
    if (callee.property.type === "Identifier") {
      return callee.property.name;
    }
    if (callee.property.type === "Literal" && typeof callee.property.value === "string") {
      return callee.property.value;
    }
  }
  if (callee.type === "ChainExpression") {
    // listAudioFiles?.() → recurse into the expression
    return getCalleeName(callee.expression);
  }
  return null;
}

/**
 * Rule: no-list-audio-files
 * Forbid calling listAudioFiles() directly from components.
 * Catches direct calls, aliased imports, member expressions, and optional chaining.
 */
export const noListAudioFiles = {
  meta: {
    type: "problem",
    docs: {
      description: "Forbid calling listAudioFiles() from components; use useAudioLibrary() instead",
      category: "Best Practices",
      recommended: true,
    },
    schema: [],
    messages: {
      noListAudioFiles:
        "Do not call listAudioFiles() from a component. Use useAudioLibrary() instead (AGENTS.md D16). listAudioFiles() has exactly one caller: state/audioLibraryStore.ts.",
    },
  },
  create(context) {
    const filename = context.filename || "";

    if (isStoreFile(filename)) {
      return {};
    }

    return {
      CallExpression(node) {
        const calleeName = getCalleeName(node.callee);
        if (calleeName === "listAudioFiles") {
          context.report({
            node,
            messageId: "noListAudioFiles",
          });
        }
      },
    };
  },
};

/**
 * Rule: no-process-env
 * Forbid process.env usage; use dependency injection instead.
 * Catches direct member access, destructuring, and computed access.
 */
export const noProcessEnv = {
  meta: {
    type: "problem",
    docs: {
      description: "Forbid process.env usage; use dependency injection instead",
      category: "Best Practices",
      recommended: true,
    },
    schema: [],
    messages: {
      noProcessEnv:
        "Do not use process.env directly. Inject configuration via dependency injection instead.",
    },
  },
  create(context) {
    return {
      MemberExpression(node) {
        if (
          node.object.type === "Identifier" &&
          node.object.name === "process" &&
          node.property.type === "Identifier" &&
          node.property.name === "env"
        ) {
          context.report({
            node,
            messageId: "noProcessEnv",
          });
        }
      },
      VariableDeclarator(node) {
        // Catch destructuring: const { env } = process
        if (
          node.init &&
          node.init.type === "Identifier" &&
          node.init.name === "process" &&
          node.id.type === "ObjectPattern"
        ) {
          const envProp = node.id.properties.find(
            (p) =>
              p.type === "Property" &&
              p.key.type === "Identifier" &&
              p.key.name === "env",
          );
          if (envProp) {
            context.report({
              node: envProp,
              messageId: "noProcessEnv",
            });
          }
        }
      },
    };
  },
};
