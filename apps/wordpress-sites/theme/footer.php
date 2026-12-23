</main>
<footer class="foot">
  <div class="wrap cols">
    <div class="who">
      <b><?php bloginfo('name'); ?></b>
<?php foreach (ripple_site('address', []) as $line) : ?>
      <span><?php echo esc_html($line); ?></span>
<?php endforeach; ?>
<?php if (ripple_site('phone')) : ?>
      <span><?php echo esc_html(ripple_site('phone')); ?></span>
<?php endif; ?>
<?php if (ripple_site('email')) : ?>
      <a href="mailto:<?php echo esc_attr(ripple_site('email')); ?>"><?php echo esc_html(ripple_site('email')); ?></a>
<?php endif; ?>
    </div>
<?php foreach (ripple_site('footer', []) as $title => $links) : ?>
    <div><b><?php echo esc_html($title); ?></b><ul><?php ripple_links($links); ?></ul></div>
<?php endforeach; ?>
  </div>
  <div class="wrap legal"><span>&copy; <?php echo esc_html(current_datetime()->format('Y') . ' ' . get_bloginfo('name')); ?></span><span>A fictional organisation in a RIPPLE training exercise</span></div>
</footer>
<?php wp_footer(); ?>
</body>
</html>
