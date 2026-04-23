/**
 * SortableJS: signals ↔ devices ↔ persons; row trash buttons.
 * Unassign: drag signal to Unassigned list, or device to Ungrouped (or any person list).
 */
(function () {
  async function putSignalDevice(signalId, deviceId) {
    const r = await fetch("/api/signals/" + signalId + "/device", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ device_id: deviceId }),
    });
    if (!r.ok) throw new Error(await r.text());
  }

  async function putDevicePerson(deviceId, personId) {
    const r = await fetch("/api/devices/" + deviceId + "/person", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ person_id: personId }),
    });
    if (!r.ok) throw new Error(await r.text());
  }

  async function deletePerson(personId) {
    const r = await fetch("/api/persons/" + personId, { method: "DELETE" });
    if (!r.ok) throw new Error(await r.text());
  }

  async function putPersonUpdate(personId, name, label) {
    const r = await fetch("/api/persons/" + personId, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: name, label: label != null ? String(label) : "" }),
    });
    if (!r.ok) throw new Error(await r.text());
  }

  async function putDeviceName(deviceId, name) {
    const r = await fetch("/api/devices/" + deviceId, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: name }),
    });
    if (!r.ok) throw new Error(await r.text());
  }

  function reload() {
    window.location.reload();
  }

  const SIGNAL_GROUP = "rf-signals";
  const DEVICE_GROUP = "rf-devices";

  const signalSortableOpts = {
    group: { name: SIGNAL_GROUP, pull: true, put: true },
    animation: 150,
    draggable: ".sig-card[data-signal-id]",
    filter: ".drop-hint, .rf-row-trash",
    preventOnFilter: false,
  };

  function applyLooseSignalsFilter() {
    const input = document.getElementById("loose-signals-filter");
    const loose = document.getElementById("loose-signals");
    if (!input || !loose) return;
    const raw = input.value.trim().toLowerCase();
    const tokens = raw.split(/\s+/).filter(Boolean);
    loose.querySelectorAll(".sig-card").forEach(function (card) {
      const sid = card.getAttribute("data-signal-id");
      const moreRow = !sid;
      if (moreRow) {
        card.classList.toggle("rf-filter-hidden", tokens.length > 0);
        return;
      }
      const hay = (card.getAttribute("data-search") || card.textContent || "").toLowerCase();
      const match =
        tokens.length === 0 || tokens.every(function (t) { return hay.indexOf(t) !== -1; });
      card.classList.toggle("rf-filter-hidden", !match);
    });
  }

  function applyPeopleFilter() {
    const input = document.getElementById("people-filter");
    if (!input) return;
    const raw = input.value.trim().toLowerCase();
    const tokens = raw.split(/\s+/).filter(Boolean);
    document.querySelectorAll(".person-box").forEach(function (box) {
      if (tokens.length === 0) {
        box.classList.remove("rf-filter-hidden");
        return;
      }
      // Build search text from person name, label, and device names
      const personName = (box.querySelector(".pname") || {}).textContent || "";
      const personMeta = (box.querySelector(".pmeta") || {}).textContent || "";
      const deviceNames = Array.from(box.querySelectorAll(".dname")).map(function (el) { return el.textContent; }).join(" ");
      const hay = (personName + " " + personMeta + " " + deviceNames).toLowerCase();
      const match = tokens.every(function (t) { return hay.indexOf(t) !== -1; });
      box.classList.toggle("rf-filter-hidden", !match);
    });
  }

  function initGrouping() {
    const loose = document.getElementById("loose-signals");
    if (!loose || typeof Sortable === "undefined") return;

    const filterLoose = document.getElementById("loose-signals-filter");
    if (filterLoose) {
      filterLoose.addEventListener("input", applyLooseSignalsFilter);
      filterLoose.addEventListener("change", applyLooseSignalsFilter);
      applyLooseSignalsFilter();
    }

    const filterPeople = document.getElementById("people-filter");
    if (filterPeople) {
      filterPeople.addEventListener("input", applyPeopleFilter);
    }

    document.querySelectorAll(".signal-drop").forEach(function (drop) {
      new Sortable(drop, Object.assign({}, signalSortableOpts, {
        onAdd: async function (evt) {
          const item = evt.item;
          const to = evt.to;
          const sid = item.getAttribute("data-signal-id");
          const did = to.getAttribute("data-device-id");
          if (!sid || !did) return;
          if (evt.from === evt.to) return;
          try {
            await putSignalDevice(parseInt(sid, 10), parseInt(did, 10));
            reload();
          } catch (e) {
            console.error(e);
            alert("Could not assign signal");
            reload();
          }
        },
      }));
    });

    new Sortable(loose, Object.assign({}, signalSortableOpts, {
      onAdd: async function (evt) {
        const item = evt.item;
        const sid = item.getAttribute("data-signal-id");
        if (!sid) return;
        if (evt.from === evt.to) return;
        try {
          await putSignalDevice(parseInt(sid, 10), null);
          reload();
        } catch (e) {
          console.error(e);
          alert("Could not unassign signal");
          reload();
        }
      },
    }));

    function setSignalDropsPointerEvents(enabled) {
      document.querySelectorAll(".signal-drop").forEach(function (el) {
        el.style.pointerEvents = enabled ? "" : "none";
      });
    }

    // Nested Sortable: .signal-drop inside each .device-box steals hits and blocks
    // dragging devices between people. Disable pointer events on signal lists while
    // a device drag is active. Do not use forceFallback — it often breaks drag with handle.
    const deviceOpts = {
      group: { name: DEVICE_GROUP, pull: true, put: true },
      animation: 150,
      draggable: ".device-box[data-device-id]",
      handle: ".device-head .grip",
      emptyInsertThreshold: 48,
      onStart: function () {
        setSignalDropsPointerEvents(false);
      },
      onEnd: function () {
        setSignalDropsPointerEvents(true);
      },
    };

    document.querySelectorAll(".device-sort-root").forEach(function (root) {
      new Sortable(root, Object.assign({}, deviceOpts, {
        onAdd: async function (evt) {
          const item = evt.item;
          if (!item.classList.contains("device-box")) return;
          if (evt.from === evt.to) return;
          const devId = parseInt(item.getAttribute("data-device-id"), 10);
          if (!devId) return;
          let personId = null;
          if (evt.to.getAttribute("data-ungrouped") === "true") {
            personId = null;
          } else {
            const pid = evt.to.getAttribute("data-person-id");
            personId = pid ? parseInt(pid, 10) : null;
          }
          try {
            await putDevicePerson(devId, personId);
            reload();
          } catch (e) {
            console.error(e);
            alert("Could not move device");
            reload();
          }
        },
      }));
    });

    /* Grip starts device drag; stop click bubbling so <summary> does not toggle <details> */
    document.querySelectorAll(".device-head .grip").forEach(function (grip) {
      grip.addEventListener("click", function (e) {
        e.stopPropagation();
      });
    });

    document.querySelectorAll(".rf-signal-trash").forEach(function (btn) {
      btn.addEventListener("click", async function (e) {
        e.preventDefault();
        e.stopPropagation();
        const sid = btn.getAttribute("data-signal-id");
        if (!sid) return;
        try {
          await putSignalDevice(parseInt(sid, 10), null);
          reload();
        } catch (err) {
          console.error(err);
          alert("Could not unassign signal");
        }
      });
    });

    document.querySelectorAll(".rf-device-trash").forEach(function (btn) {
      btn.addEventListener("click", async function (e) {
        e.preventDefault();
        e.stopPropagation();
        const did = btn.getAttribute("data-device-id");
        if (!did) return;
        try {
          await putDevicePerson(parseInt(did, 10), null);
          reload();
        } catch (err) {
          console.error(err);
          alert("Could not remove device from person");
        }
      });
    });

    document.querySelectorAll(".rf-person-trash").forEach(function (btn) {
      btn.addEventListener("click", async function (e) {
        e.preventDefault();
        e.stopPropagation();
        const pid = btn.getAttribute("data-person-id");
        if (!pid) return;
        const head = btn.closest(".person-head");
        const name =
          (head &&
            head.querySelector(".rf-person-name") &&
            head.querySelector(".rf-person-name").textContent.trim()) ||
          "this person";
        if (
          !confirm(
            'Remove person "' + name + '"? Their devices will move to Ungrouped.'
          )
        ) {
          return;
        }
        try {
          await deletePerson(parseInt(pid, 10));
          reload();
        } catch (err) {
          console.error(err);
          alert("Could not remove person");
        }
      });
    });

    const bp = document.getElementById("btn-new-person");
    const bd = document.getElementById("btn-new-device");
    const dlgP = document.getElementById("dlg-person");
    const dlgD = document.getElementById("dlg-device");
    if (bp && dlgP) {
      bp.addEventListener("click", function () {
        dlgP.showModal();
      });
    }
    if (bd && dlgD) {
      bd.addEventListener("click", function () {
        dlgD.showModal();
      });
    }

    const formP = document.getElementById("form-person");
    if (formP) {
      formP.addEventListener("submit", async function (e) {
        e.preventDefault();
        const fd = new FormData(formP);
        const body = {
          name: fd.get("name"),
          label: fd.get("label") || "",
        };
        const r = await fetch("/api/persons", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        if (r.ok) reload();
        else alert("Failed to create person");
      });
    }

    const formD = document.getElementById("form-device");
    if (formD) {
      formD.addEventListener("submit", async function (e) {
        e.preventDefault();
        const fd = new FormData(formD);
        const body = { name: fd.get("name"), person_id: null };
        const r = await fetch("/api/devices", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        if (r.ok) reload();
        else alert("Failed to create device");
      });
    }

    var dlgEditP = document.getElementById("dlg-edit-person");
    var dlgEditD = document.getElementById("dlg-edit-device");
    var formEditP = document.getElementById("form-edit-person");
    var formEditD = document.getElementById("form-edit-device");
    var btnCancelP = document.getElementById("btn-edit-person-cancel");
    var btnCancelD = document.getElementById("btn-edit-device-cancel");

    if (btnCancelP && dlgEditP) {
      btnCancelP.addEventListener("click", function () {
        dlgEditP.close();
      });
    }
    if (btnCancelD && dlgEditD) {
      btnCancelD.addEventListener("click", function () {
        dlgEditD.close();
      });
    }

    document.querySelectorAll(".rf-name-edit[data-person-id]").forEach(function (btn) {
      btn.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        if (!dlgEditP) return;
        var elId = document.getElementById("edit-person-id");
        var elName = document.getElementById("edit-person-name");
        var elLabel = document.getElementById("edit-person-label");
        if (!elId || !elName || !elLabel) return;
        elId.value = btn.getAttribute("data-person-id") || "";
        elName.value = btn.getAttribute("data-person-name") || "";
        elLabel.value = btn.getAttribute("data-person-label") || "";
        dlgEditP.showModal();
      });
    });

    document.querySelectorAll(".rf-name-edit[data-device-id]").forEach(function (btn) {
      btn.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        if (!dlgEditD) return;
        var elId = document.getElementById("edit-device-id");
        var elName = document.getElementById("edit-device-name");
        if (!elId || !elName) return;
        elId.value = btn.getAttribute("data-device-id") || "";
        elName.value = btn.getAttribute("data-device-name") || "";
        dlgEditD.showModal();
      });
    });

    if (formEditP) {
      formEditP.addEventListener("submit", async function (e) {
        e.preventDefault();
        var fd = new FormData(formEditP);
        var id = fd.get("person_id");
        var name = String(fd.get("name") || "").trim();
        if (!name || !id) return;
        try {
          await putPersonUpdate(parseInt(String(id), 10), name, fd.get("label") || "");
          dlgEditP.close();
          reload();
        } catch (err) {
          console.error(err);
          alert("Could not save person");
        }
      });
    }

    if (formEditD) {
      formEditD.addEventListener("submit", async function (e) {
        e.preventDefault();
        var fd = new FormData(formEditD);
        var id = fd.get("device_id");
        var name = String(fd.get("name") || "").trim();
        if (!name || !id) return;
        try {
          await putDeviceName(parseInt(String(id), 10), name);
          dlgEditD.close();
          reload();
        } catch (err) {
          console.error(err);
          alert("Could not save device name");
        }
      });
    }
  }

  function initDeviceDetail() {
    const root = document.querySelector(".rf-device-detail");
    if (!root) return;
    const deviceId = root.getAttribute("data-device-id");
    if (!deviceId) return;

    const dlgEdit = document.getElementById("dlg-device-edit");
    const btnEdit = document.getElementById("rf-dd-btn-edit");
    const btnEditCancel = document.getElementById("rf-dd-edit-cancel");
    if (btnEdit && dlgEdit) {
      btnEdit.addEventListener("click", function () {
        dlgEdit.showModal();
      });
    }
    if (btnEditCancel && dlgEdit) {
      btnEditCancel.addEventListener("click", function () {
        dlgEdit.close();
      });
    }

    const tagInput = document.getElementById("rf-dd-tag-input");
    const tagAdd = document.getElementById("rf-dd-tag-add");
    function addTag() {
      const raw = tagInput && tagInput.value ? tagInput.value.trim() : "";
      if (!raw) return;
      fetch("/api/devices/" + deviceId + "/tags", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: raw }),
      })
        .then(function (r) {
          if (r.ok) window.location.reload();
          else alert("Tag kon niet worden toegevoegd");
        })
        .catch(function () {
          alert("Tag kon niet worden toegevoegd");
        });
    }
    if (tagAdd) {
      tagAdd.addEventListener("click", addTag);
    }
    if (tagInput) {
      tagInput.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
          e.preventDefault();
          addTag();
        }
      });
    }

    root.querySelectorAll(".rf-dd-tag-del").forEach(function (btn) {
      btn.addEventListener("click", function (e) {
        e.preventDefault();
        const name = btn.getAttribute("data-tag-name");
        if (!name) return;
        if (!confirm('Tag "' + name + '" verwijderen?')) return;
        fetch(
          "/api/devices/" + deviceId + "/tags?name=" + encodeURIComponent(name),
          { method: "DELETE" }
        )
          .then(function (r) {
            if (r.ok) window.location.reload();
            else alert("Tag verwijderen mislukt");
          })
          .catch(function () {
            alert("Tag verwijderen mislukt");
          });
      });
    });

    // Person edit / unlink
    const personCard = root.querySelector(".rf-dd-person-link[data-person-id]");
    const dlgEditPerson = document.getElementById("dlg-edit-person-dd");
    const btnEditPerson = document.getElementById("rf-dd-btn-edit-person");
    const btnUnlinkPerson = document.getElementById("rf-dd-btn-unlink-person");
    const btnPersonSave = document.getElementById("rf-dd-person-save");
    const btnPersonCancel = document.getElementById("rf-dd-person-cancel");
    const inPersonName = document.getElementById("dd-person-name");
    const inPersonLabel = document.getElementById("dd-person-label");

    if (btnEditPerson && dlgEditPerson && personCard) {
      btnEditPerson.addEventListener("click", function () {
        inPersonName.value = personCard.getAttribute("data-person-name") || "";
        inPersonLabel.value = personCard.getAttribute("data-person-label") || "";
        dlgEditPerson.showModal();
      });
    }
    if (btnPersonCancel && dlgEditPerson) {
      btnPersonCancel.addEventListener("click", function () { dlgEditPerson.close(); });
    }
    if (btnPersonSave && dlgEditPerson && personCard) {
      btnPersonSave.addEventListener("click", function () {
        const pid = personCard.getAttribute("data-person-id");
        const name = inPersonName.value.trim();
        if (!name || !pid) return;
        fetch("/api/persons/" + pid, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: name, label: inPersonLabel.value.trim() }),
        }).then(function (r) {
          if (r.ok) window.location.reload();
          else alert("Opslaan mislukt");
        }).catch(function () { alert("Opslaan mislukt"); });
      });
    }
    if (btnUnlinkPerson && personCard) {
      btnUnlinkPerson.addEventListener("click", function () {
        if (!confirm("Persoon ontkoppelen van dit device?")) return;
        fetch("/api/devices/" + deviceId + "/person", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ person_id: null }),
        }).then(function (r) {
          if (r.ok) window.location.reload();
          else alert("Ontkoppelen mislukt");
        }).catch(function () { alert("Ontkoppelen mislukt"); });
      });
    }

    // Signal unlink
    document.querySelectorAll(".rf-dd-sig-unlink").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const sid = btn.getAttribute("data-signal-id");
        if (!sid) return;
        if (!confirm("Signaal ontkoppelen van dit device?")) return;
        fetch("/api/signals/" + sid + "/device", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ device_id: null }),
        }).then(function (r) {
          if (r.ok) window.location.reload();
          else alert("Ontkoppelen mislukt");
        }).catch(function () { alert("Ontkoppelen mislukt"); });
      });
    });

    const dlgLink = document.getElementById("dlg-link-signal");
    const btnLink = document.getElementById("rf-dd-btn-link-signal");
    const btnLinkClose = document.getElementById("rf-dd-loose-close");
    if (btnLink && dlgLink) {
      btnLink.addEventListener("click", function () {
        dlgLink.showModal();
      });
    }
    if (btnLinkClose && dlgLink) {
      btnLinkClose.addEventListener("click", function () {
        dlgLink.close();
      });
    }

    const looseFilter = document.getElementById("rf-dd-loose-filter");
    const looseList = document.getElementById("rf-dd-loose-list");
    function applyLooseFilter() {
      if (!looseFilter || !looseList) return;
      const raw = looseFilter.value.trim().toLowerCase();
      const tokens = raw.split(/\s+/).filter(Boolean);
      looseList.querySelectorAll(".rf-dd-loose-row").forEach(function (row) {
        const hay = (row.getAttribute("data-search") || row.textContent || "").toLowerCase();
        const match = tokens.length === 0 || tokens.every(function (t) {
          return hay.indexOf(t) !== -1;
        });
        row.classList.toggle("rf-filter-hidden", !match);
      });
    }
    if (looseFilter) {
      looseFilter.addEventListener("input", applyLooseFilter);
    }

    document.querySelectorAll(".rf-dd-link-one").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const sid = btn.getAttribute("data-signal-id");
        if (!sid) return;
        fetch("/api/signals/" + sid + "/device", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ device_id: parseInt(deviceId, 10) }),
        })
          .then(function (r) {
            if (r.ok) window.location.reload();
            else alert("Koppelen mislukt");
          })
          .catch(function () {
            alert("Koppelen mislukt");
          });
      });
    });

    const corr = document.getElementById("rf-corr-banner");
    if (corr) {
      const sid = corr.getAttribute("data-signal-id");
      const key = "rfw_corr_dismiss_" + deviceId + "_" + sid;
      if (sessionStorage.getItem(key) === "1") {
        corr.style.display = "none";
      } else {
        const yes = document.getElementById("rf-corr-yes");
        const no = document.getElementById("rf-corr-no");
        if (yes) {
          yes.addEventListener("click", function () {
            fetch("/api/signals/" + sid + "/device", {
              method: "PUT",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ device_id: parseInt(deviceId, 10) }),
            })
              .then(function (r) {
                if (r.ok) window.location.reload();
                else alert("Signaal kon niet worden gekoppeld");
              })
              .catch(function () {
                alert("Signaal kon niet worden gekoppeld");
              });
          });
        }
        if (no) {
          no.addEventListener("click", function () {
            sessionStorage.setItem(key, "1");
            corr.style.display = "none";
          });
        }
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      initGrouping();
      initDeviceDetail();
    });
  } else {
    initGrouping();
    initDeviceDetail();
  }
})();
