/**
 * ripple_skins admin page
 *
 * @licstart  The following is the entire license notice for the
 * JavaScript code in this file.
 * GNU GPLv3+
 * @licend
 */
window.rcmail && rcmail.addEventListener('init', function() {
    rcmail.register_command('plugin.ripple_skins-save', function() {
        rcmail.set_busy(true, 'loading');
        rcmail.gui_objects.ripple_skins_form.submit();
    }, true);
});
