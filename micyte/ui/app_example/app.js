// The example app: a list of jobs. It runs in the app frame, after the bridge.
//
// The frame makes no request. Everything this script knows arrives in `payload`, and
// everything it changes it asks for with MyCiteApp.write(...), which answers a promise of
// {ok, status, result}. See docs/wiki/85-writing-an-app.md.
(function () {
  "use strict";

  var TYPE = "jobs_example_job";
  var STATUSES = ["queued", "running", "done"];

  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    if (text !== undefined) node.textContent = text;   // what was kept is set as text, never as markup
    return node;
  }

  MyCiteApp.register("jobs_example", function (payload, mount) {
    var kind = payload.records[TYPE];
    var sandbox = payload.sandbox.id;
    var said = el("p", { class: "said", role: "status" });

    // After a write the script changes what it was handed and draws again. The next time
    // the app is opened, the host hands it the same thing from the store.
    function redraw() { draw(); }

    function tell(result) {
      said.textContent = result.ok ? "" : (result.result.error || "That was not saved.");
      return result.ok;
    }

    function draw() {
      mount.textContent = "";
      mount.appendChild(el("h1", {}, payload.app.title));
      (payload.problems || []).forEach(function (problem) {
        mount.appendChild(el("p", { class: "said" }, problem));
      });

      var list = el("ul", { class: "jobs" });
      kind.rows.forEach(function (row) {
        var item = el("li", { "data-node": row.node });
        item.appendChild(el("span", { class: "job" }, row.fields.title));
        item.appendChild(el("span", { class: "machine" }, row.fields.machine));

        var status = el("select", { "aria-label": "Status of " + row.fields.title });
        STATUSES.forEach(function (name) {
          var option = el("option", { value: name }, name);
          if (name === row.fields.status) option.selected = true;
          status.appendChild(option);
        });
        status.disabled = !payload.can_write;
        status.addEventListener("change", function () {
          // save_instance replaces the record: send every field, not only the changed one.
          // `was` is the record as this page last read it; the host refuses the save when
          // somebody has changed or replaced the record since.
          var fields = { title: row.fields.title, machine: row.fields.machine, status: status.value };
          MyCiteApp.write("app/save_instance",
            { sandbox_id: sandbox, node: row.node, fields: fields, was: row.fields })
            .then(function (result) {
              if (tell(result)) row.fields = fields;
              redraw();
            });
        });
        item.appendChild(status);

        var remove = el("button", { type: "button" }, "Delete");
        remove.disabled = !payload.can_write;
        remove.addEventListener("click", function () {
          // A delete is confirmed with the record's own title, and carries `was` too.
          MyCiteApp.write("app/delete_instance",
            { sandbox_id: sandbox, node: row.node, confirm: row.fields.title, was: row.fields })
            .then(function (result) {
              if (tell(result)) kind.rows.splice(kind.rows.indexOf(row), 1);
              redraw();
            });
        });
        item.appendChild(remove);
        list.appendChild(item);
      });
      if (!kind.rows.length) list.appendChild(el("li", { class: "none" }, "No jobs yet."));
      mount.appendChild(list);

      // Not a <form>: the frame is sandboxed without allow-forms, so a form is never
      // submitted and its submit event never fires. A button's click does the work.
      var form = el("div", { class: "add" });
      var title = el("input", { name: "title", placeholder: "Job", maxlength: "64" });
      var machine = el("input", { name: "machine", placeholder: "Machine", maxlength: "64" });
      var add = el("button", { type: "button", class: "add-job" }, "Add job");
      add.disabled = !payload.can_write;
      form.appendChild(title);
      form.appendChild(machine);
      form.appendChild(add);
      function addJob() {
        var fields = { title: title.value, machine: machine.value, status: STATUSES[0] };
        MyCiteApp.write("app/create_instance",
          { sandbox_id: sandbox, type_node: kind.type_node, fields: fields })
          .then(function (result) {
            // The host answers the node the record was given.
            if (tell(result)) kind.rows.push({ node: result.result.node, fields: fields });
            redraw();
          });
      }
      add.addEventListener("click", addJob);
      [title, machine].forEach(function (input) {
        input.addEventListener("keydown", function (event) {
          if (event.key === "Enter" && payload.can_write) addJob();
        });
      });
      mount.appendChild(form);
      mount.appendChild(said);
      if (!payload.can_write) {
        mount.appendChild(el("p", { class: "said" }, "This page is reading only."));
      }
    }

    draw();
  });
})();
