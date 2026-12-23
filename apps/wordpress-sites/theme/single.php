<?php get_header(); while (have_posts()) : the_post(); ?>
<div class="pagehead"><div class="wrap">
  <a class="back" href="<?php echo esc_url(home_url('/news/')); ?>"><?php echo esc_html(ripple_site('news_title', 'News')); ?></a>
  <h1><?php the_title(); ?></h1>
  <p class="lead"><time><?php echo esc_html(get_the_date('l j F Y')); ?></time></p>
</div></div>
<div class="wrap article"><div class="prose"><?php the_post_thumbnail('large'); the_content(); ?></div></div>
<?php endwhile; get_footer();
