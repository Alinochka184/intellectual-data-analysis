"use strict";

(() => {
    const storage = window.localStorage;
    const sessionKeys = new Set(["TaipyClientId", "TaipyBlockUi"]);
    const values = new Map();
    const getItem = Storage.prototype.getItem;
    const setItem = Storage.prototype.setItem;
    const removeItem = Storage.prototype.removeItem;

    Storage.prototype.getItem = function (key) {
        if (this === storage && sessionKeys.has(String(key))) {
            return values.has(String(key)) ? values.get(String(key)) : null;
        }
        return getItem.call(this, key);
    };

    Storage.prototype.setItem = function (key, value) {
        if (this === storage && sessionKeys.has(String(key))) {
            values.set(String(key), String(value));
            return;
        }
        return setItem.call(this, key, value);
    };

    Storage.prototype.removeItem = function (key) {
        if (this === storage && sessionKeys.has(String(key))) {
            values.delete(String(key));
            return;
        }
        return removeItem.call(this, key);
    };
})();
