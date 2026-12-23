<?php get_header(); while (have_posts()) : the_post(); ?>
<div class="pagehead"><div class="wrap">
<?php if ($parent = wp_get_post_parent_id()) : ?>
  <a class="back" href="<?php echo esc_url(get_permalink($parent)); ?>"><?php echo esc_html(get_the_title($parent)); ?></a>
<?php endif; ?>
  <h1><?php the_title(); ?></h1>
<?php if (has_excerpt()) : ?>
  <p class="lead"><?php echo esc_html(get_the_excerpt()); ?></p>
<?php endif; ?>
</div></div>
<div class="wrap article"><div class="prose"><?php the_content(); ?></div></div>
<?php endwhile; get_footer();
