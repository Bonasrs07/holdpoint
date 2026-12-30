// The panel's files are served by Pages. Only /api goes further, to the Python Worker.
export default {
  fetch(request, env) {
    return env.WORKER.fetch(request);
  },
};
