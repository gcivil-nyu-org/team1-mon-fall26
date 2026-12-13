// O-05: a photo over the size limit used to reach nginx, which answered with
// its plain "413 Request Entity Too Large" page and everything typed in the
// form was lost. Check the size as soon as a photo is picked instead: keep
// the form as it is, clear the photo and say why.
(function () {
  function messageFor(input) {
    var id = input.id + "-size-error";
    var message = document.getElementById(id);
    if (!message) {
      message = document.createElement("p");
      message.id = id;
      message.className = "errorlist photo-size-error";
      message.setAttribute("role", "alert");
      var field = input.closest(".field") || input.parentNode;
      field.appendChild(message);
    }
    return message;
  }

  document.addEventListener(
    "change",
    function (event) {
      var input = event.target;
      if (!input.matches || !input.matches("input[type=file][data-max-mb]")) return;
      var limit = Number(input.dataset.maxMb);
      var file = input.files && input.files[0];
      var tooBig = file && file.size > limit * 1024 * 1024;
      var message = document.getElementById(input.id + "-size-error");
      if (!tooBig) {
        if (message) message.remove();
        return;
      }
      messageFor(input).textContent =
        "This photo is " + (file.size / 1024 / 1024).toFixed(1) +
        " MB. Choose one smaller than " + limit + " MB.";
      input.value = "";
      // Don't let the page's own preview show the photo that was refused.
      event.stopImmediatePropagation();
    },
    true
  );
})();
