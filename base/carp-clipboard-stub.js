/* CARP: stub navigator.clipboard so noVNC never triggers the browser clipboard permission prompt */
(function() {
  try {
    var stub = {
      readText: function() { return Promise.resolve(''); },
      read: function() { return Promise.resolve([]); },
      writeText: function() { return Promise.resolve(); },
      write: function() { return Promise.resolve(); },
      addEventListener: function() {},
      removeEventListener: function() {},
      dispatchEvent: function() { return true; }
    };
    Object.defineProperty(navigator, 'clipboard', { get: function() { return stub; }, configurable: true });
  } catch (e) {}
})();
